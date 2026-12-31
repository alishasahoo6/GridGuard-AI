"""Temporary output, loopback-only API and resource instrumentation."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
from socket import socket
from threading import Event, Thread
from time import monotonic, perf_counter_ns
from unittest.mock import patch

from fastapi import FastAPI
import uvicorn

from src.api.routers import live_diagnostics, telemetry
from src.diagnostic_validation.reporting import manifest, save_json
from src.telemetry.broker import HOST
from src.telemetry.validation import require, wait_for


ROOT = Path(__file__).resolve().parents[2] / "artifacts/mqtt-local/phase-10-5"
DEVICES = "/api/v1/telemetry/simulated/devices"


def record(name, data):
    path = ROOT / name
    path.mkdir(exist_ok=True, parents=True)
    save_json(path / "summary.json", data)
    manifest(path)
    print(name, json.dumps(data), flush=True)


@contextmanager
def api(path):
    """Mount only the actual telemetry routers. Use one private, temporary HTTP bearer."""
    token = secrets.token_urlsafe(32)
    application = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    application.include_router(telemetry.router)
    application.include_router(live_diagnostics.router)
    with (patch.object(telemetry, "DATABASE", path),
          patch.dict(os.environ, GRIDGUARD_RESEARCH_TOKEN=token), socket() as listener):
        listener.bind((HOST, 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(application, host=HOST, port=port, loop="asyncio", ws="none",
                                               proxy_headers=False, access_log=False, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()

        def request(suffix="", *, expected=200, auth=True, method="GET", **extra):
            headers = {"Authorization": "Bearer " + token} if auth else {}
            conn = HTTPConnection(HOST, port, timeout=15)
            try:
                start = perf_counter_ns()
                conn.request(method, DEVICES + suffix, headers={**headers, **extra})
                response = conn.getresponse()
                body = json.loads(response.read())
                end = perf_counter_ns()
                require(response.status == expected, f"Unexpected telemetry status {response.status} on {suffix}")
                if expected == 200:
                    require(response.getheader("Cache-Control") == "private, no-store", "Cache policy missing")
                return body, start, end
            finally:
                conn.close()

        try:
            wait_for(lambda: server.started)
            yield request
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            require(not thread.is_alive(), "Validation API did not shut down")


def size(folder):
    return sum(p.stat().st_size for p in folder.iterdir() if p.is_file() and p.exists())


class Usage:
    """Sample application and broker RSS and CPU together with both databases and sidecars."""

    def __init__(self, pid, folder):
        import psutil
        self.pair = (psutil.Process(), psutil.Process(pid))
        self.folder = folder
        self.stop = Event()
        self.rss = [0, 0]
        self.disk = 0

    def sample(self):
        for i, p in enumerate(self.pair):
            self.rss[i] = max(self.rss[i], p.memory_info().rss)
        try:
            self.disk = max(self.disk, size(self.folder))
        except FileNotFoundError:
            pass  # SQLite can unlink a sidecar during a sample.

    def _monitor(self):
        while not self.stop.wait(.2):
            self.sample()

    def __enter__(self):
        self.cpu = [sum(p.cpu_times()[:2]) for p in self.pair]
        self.started = monotonic()
        self.sample()
        self.thread = Thread(target=self._monitor, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.sample()
        elapsed = monotonic() - self.started
        used = [sum(p.cpu_times()[:2]) - before for p, before in zip(self.pair, self.cpu)]
        self.stats = dict(sample_seconds=round(elapsed, 3), cpu_percent_of_core=round(sum(used)*100/elapsed, 2),
                          python_cpu_s=round(used[0], 3), broker_cpu_s=round(used[1], 3),
                          python_peak_mib=round(self.rss[0]/2**20, 2),
                          broker_peak_mib=round(self.rss[1]/2**20, 2), peak_disk_bytes=self.disk)
