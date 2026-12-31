"""A disposable, authenticated Mosquitto child process for the local virtual fleet."""
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

from .adapters import topic


HOST = "127.0.0.1"
READER = "gridguard_receiver"
ROOT = "gridguard/telemetry/meters"
PORTABLE = Path(__file__).resolve().parents[2] / "scratch/mqtt-tools/mosquitto"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def binaries():
    """Use an explicit installation, the local portable Windows build, or PATH."""
    suffix = ".exe" if os.name == "nt" else ""
    folder = os.getenv("GRIDGUARD_MOSQUITTO_DIR")
    if not folder and (PORTABLE / ("mosquitto" + suffix)).is_file():
        folder = PORTABLE
    result = []
    for name in ("mosquitto", "mosquitto_passwd"):
        path = Path(folder) / (name + suffix) if folder else shutil.which(name)
        if not path or not Path(path).is_file():
            raise FileNotFoundError("Set GRIDGUARD_MOSQUITTO_DIR to the Mosquitto binary directory")
        result.append(Path(path).resolve())
    return result


def _private_directory(path):
    if os.name == "nt":
        # Only the process owner needs to read the temporary broker files.
        row = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], creationflags=HIDDEN)
        sid = row.decode("ascii", errors="ignore").strip().split(",")[-1].strip('"')
        if not sid.startswith("S-1-"):
            raise RuntimeError("Cannot determine Windows owner")
        subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
                       check=True, stdout=subprocess.DEVNULL, creationflags=HIDDEN)
    else:
        path.chmod(0o700)


class Broker:
    """Passwords exist only for the life of this local test environment."""

    def __init__(self, devices, port=0, *, receipts=False):
        self.exe, self.passwd = binaries()
        self.devices = tuple(devices)
        self.receipts = receipts
        self.port = port
        self.process = None
        self._passwords = {}

    def _configure(self):
        _private_directory(self.folder)
        rules = [f"user {READER}"]
        for kind in ("reading", "heartbeat"):
            rules.append(f"topic read {ROOT}/v1/+/{kind}")
        if self.receipts:
            rules.append(f"topic write {ROOT}/v1/+/receipt")
        for device in self.devices:
            if not device.isascii() or not device.replace("_", "").isalnum() or device == READER:
                raise ValueError("Invalid virtual device account")
            rules.append(f"user {device}")
            for kind in ("reading", "heartbeat"):
                rules.append("topic write " + topic(ROOT, device, kind))
            if self.receipts:
                rules.append("topic read " + topic(ROOT, device, "receipt"))
        (self.folder / "acl").write_text("\n".join(rules) + "\n", encoding="ascii")
        self._passwords = {u: secrets.token_urlsafe(32) for u in (READER, *self.devices)}
        # Avoid command-line passwords. Mosquitto converts the private file in place.
        path = self.folder / "passwd"
        path.write_text("".join(f"{u}:{p}\n" for u, p in self._passwords.items()), encoding="ascii",
                        newline="\n")
        subprocess.run([self.passwd, "-U", "passwd"], cwd=self.folder, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN)
        if any(p in path.read_text(encoding="ascii") for p in self._passwords.values()):
            raise RuntimeError("Password file conversion failed")
        with socket.socket() as probe:
            probe.bind((HOST, self.port))
            self.port = probe.getsockname()[1]
        config = f"""listener {self.port} {HOST}
allow_anonymous false
password_file passwd
acl_file acl
use_username_as_clientid true
retain_available false
max_qos 1
message_size_limit 4096
max_queued_messages 1024
persistence false
log_dest none
"""
        (self.folder / "broker.conf").write_text(config, encoding="ascii")

    def authenticate(self, client, username):
        client.username_pw_set(username, self._passwords[username])

    def start(self):
        if self.process is not None and self.process.poll() is None:
            raise RuntimeError("Broker already running")
        self.process = subprocess.Popen([self.exe, "-c", "broker.conf"], cwd=self.folder,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, creationflags=HIDDEN)
        end = time.monotonic() + 8
        while self.process.poll() is None and time.monotonic() < end:
            try:
                with socket.create_connection((HOST, self.port), timeout=0.2):
                    return
            except OSError:
                time.sleep(0.03)
        self.stop()
        raise RuntimeError("Local Mosquitto failed to start")

    def stop(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()

    def __enter__(self):
        self._temp = TemporaryDirectory(prefix="gridguard-mqtt-")
        self.folder = Path(self._temp.name)
        try:
            self._configure()
            self.start()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc):
        self.stop()
        self._passwords.clear()
        self._temp.cleanup()
