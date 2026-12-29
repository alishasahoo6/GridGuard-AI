"""Traceable local engineering reviews. Truth labels never enter report generation."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from src.evidence_fusion.archive import DIRECTORY as FUSION

DIRECTORY = FUSION.parent / "phase-9-3"


def digest(data):
    return sha256(data.encode("utf-8")).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def table(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def manifest(directory: Path):
    files = {p.relative_to(directory).as_posix(): sha256(p.read_bytes()).hexdigest()
             for p in directory.rglob("*") if p.is_file() and p.name != "manifest.json"}
    save_json(directory / "manifest.json", files)


def peak_mib():
    """OS peak resident set for this process, including interpreter and imports."""
    if sys.platform == "win32":
        import ctypes as c
        from ctypes.wintypes import DWORD, HANDLE

        class Counters(c.Structure):
            _fields_ = [("size", DWORD), ("faults", DWORD), ("peak", c.c_size_t),
                        ("rest", c.c_size_t * 7)]

        info = Counters()
        info.size = c.sizeof(info)
        current = c.windll.kernel32.GetCurrentProcess
        current.restype = HANDLE
        read = c.windll.psapi.GetProcessMemoryInfo
        read.argtypes = (HANDLE, c.POINTER(Counters), DWORD)
        if not read(current(), c.byref(info), info.size):
            raise c.WinError()
        return info.peak / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 1024)


def investigation(case, trace):
    """Render one case, preserving the strength terms, severity and ordered actions."""
    scope = case["scope"]
    sim = scope["is_simulated"]
    mode = "Simulation" if sim else "Observed CEEW telemetry"
    start = scope["start"]
    window = f"[{start}, {scope['end_exclusive']})" if start else "Undated waveform"
    lines = ["# Electrical investigation", "", f"**{mode}** · {scope['source']} · {scope['equipment']}",
             f"Run `{scope['run']}` · {window}", "", f"**Outcome** `{case['outcome']}`",
             "Review leads only. No fault, cause or theft is confirmed. Ranks apply within this case.",
             "", "## Evidence", "", f"Provenance `{scope['provenance']}`", trace]
    for key, m in sorted(case["measurements"].items()):
        lines.append(f"- {key} = {m['value']} {m['unit']}")
    for limit in case["limitations"]:
        lines.append(f"- Limitation — {limit}")
    if case["hypotheses"]:
        lines.extend(["", "## Competing explanations"])
    actions = case["verification"]
    for row in case["hypotheses"]:
        name, strength = row["hypothesis"], row["strength"]
        terms = strength["terms"]
        if (not strength["inputs"] or not set(strength["inputs"]) <= case["measurements"].keys()
                or sum(terms.values()) != strength["points"]
                or not any(name in step["hypotheses"] for step in actions)):
            raise ValueError("Untraceable finding")
        lines.extend(["", f"### Rank {row['rank'] or 'withheld'} · {name}",
                      f"Severity {row['severity']} · Evidence {strength['band']} ({strength['points']})",
                      f"- {strength['family']} — " + ", ".join(strength["inputs"]),
                      "- Terms — " + ", ".join(f"{k} {v:+d}" for k, v in terms.items()),
                      "- Uncertainty — " + strength["uncertainty"]])
        for heading, values in (("Support", row["supporting_evidence"]),
                                ("Counterevidence", row["contradictory_evidence"]),
                                ("Missing", row["missing_measurements"] + strength["missing_context"]),
                                ("Alternatives", row["alternative_explanations"]),
                                ("Shares evidence with", strength["shared_with"]),
                                ("Blocked by", strength["blockers"])):
            if values:
                lines.append(f"- {heading} — " + " · ".join(values))
    lines.extend(["", "## Engineering checks", ""])
    for step in actions:
        lines.append(f"- Priority {step['priority']} — {step['action']}")
    if not actions:
        if case["outcome"] != "no_rule_triggered":
            raise ValueError("Missing investigation steps")
        lines.append("No additional check triggered for the available measurements.")
    return "\n".join(lines) + "\n"
