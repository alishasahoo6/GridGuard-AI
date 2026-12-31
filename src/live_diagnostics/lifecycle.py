"""State changes driven only by sealed evidence. Silence cannot clear an alarm."""
from src.electrical.diagnostics import CHANNEL, CONFLICT, GAP, INTERRUPTION, RECOVERY, SUPPLY

from .engine import POLICY


PRIORITY = ("info", "review", "elevated", "high")
SIGNAL = {INTERRUPTION: "supply_interruption", RECOVERY: "supply_recovery",
          SUPPLY: "meter_inconsistency", CONFLICT: "meter_inconsistency",
          "abnormal_current": "abnormal_loading", "low_frequency": "frequency_deviation",
          "high_frequency": "frequency_deviation"}


def _severity(start, end, reported="review"):
    minutes = (end - start) / 60_000
    duration = "high" if minutes >= POLICY.high_minutes else (
        "elevated" if minutes >= POLICY.elevated_minutes else "review")
    return max((reported, duration), key=PRIORITY.index)


def _events(db, device, source_id, slot):
    start, end = slot["start_ms"], slot["end_ms"]
    active = {r["kind"]: r for r in db.execute(
        "SELECT * FROM diagnostic_events WHERE device=? AND status='active'", (device,))}
    for kind in slot["screens"]:
        old = active.pop(kind, None)
        first = old["start_ms"] if old else start
        severity = "info" if kind == RECOVERY else _severity(first, end)
        if old:
            db.execute("""UPDATE diagnostic_events SET end_ms=?,last_report=?,severity=?
                          WHERE id=?""", (end, source_id, severity, old["id"]))
        else:
            db.execute("""INSERT INTO diagnostic_events
                          (device,kind,hypothesis,start_ms,end_ms,status,severity,first_report,last_report)
                          VALUES (?,?,?,?,?,'active',?,?,?)""",
                       (device, kind, None if kind in (CHANNEL, GAP) else SIGNAL.get(kind, kind),
                        start, end, severity, source_id, source_id))
    for old in active.values():
        status = "ended" if slot["quality"] == "complete" else "interrupted"
        db.execute("UPDATE diagnostic_events SET status=?,closed_by=? WHERE id=?",
                   (status, source_id, old["id"]))


def _cleared(name, slot):
    if slot["quality"] != "complete":
        return False
    v = slot["values"]
    if name in ("undervoltage", "overvoltage"):
        return POLICY.limits.voltage_v.deviation(v["voltage"]).status == "within"
    if name == "frequency_deviation":
        return POLICY.limits.frequency_hz.deviation(v["frequency"]).status == "within"
    if name == "abnormal_loading":
        upper = slot["current_profile"]["upper_a"]
        return upper is not None and 0 < v["current"] <= upper and v["voltage"] > 0 and v["frequency"] > 0
    if name == "supply_interruption":
        return v["voltage"] > 0 and v["frequency"] > 0
    if name == "meter_inconsistency":
        return v["voltage"] > 0 and v["frequency"] > 0
    return False


def _transition(db, alert, source_id, at, state, severity):
    db.execute("""INSERT INTO transitions(alert_id,source_id,at_ms,state,severity)
                  VALUES (?,?,?,?,?)""", (alert, source_id, at, state, severity))


def update(db, device, source_id, slot=None, case=None, *, disrupted_ms=None):
    """One open alert per device and hypothesis. Track recovery independently of co-occurrences."""
    active = {r["hypothesis"]: r for r in db.execute(
        "SELECT * FROM alerts WHERE device=? AND state!='recovered'", (device,))}
    at = disrupted_ms
    if slot is not None:
        _events(db, device, source_id, slot)
        at = slot["end_ms"]
        for row in case["hypotheses"]:
            name = row["hypothesis"]
            if row["rank"] is None or name == "supply_recovery":
                continue
            old = active.pop(name, None)
            start = old["active_since_ms"] if old and old["state"] == "active" else slot["start_ms"]
            severity = _severity(start, at, row["severity"])
            if old:
                alert = old["id"]
                db.execute("""UPDATE alerts SET state='active',last_seen_ms=?,active_since_ms=?,
                              severity=?,last_report=?,hits=hits+1 WHERE id=?""",
                           (at, start, severity, source_id, alert))
                if old["state"] == "active" and old["severity"] == severity:
                    continue
            else:
                alert = db.execute("""INSERT INTO alerts(device,hypothesis,state,severity,opened_ms,
                                      active_since_ms,last_seen_ms,first_report,last_report,hits)
                                      VALUES (?,?,'active',?,?,?,?,?,?,1)""",
                                   (device, name, severity, start, start, at, source_id, source_id)).lastrowid
            _transition(db, alert, source_id, at, "active", severity)
    for name, old in active.items():
        cleared = (slot is not None and case["outcome"] != "insufficient_evidence"
                   and not any(h["hypothesis"] == name for h in case["hypotheses"])
                   and _cleared(name, slot))
        state = "recovered" if cleared else "unverified"
        if old["state"] == state:
            continue
        db.execute("""UPDATE alerts SET state=?,recovered_ms=?,recovery_report=? WHERE id=?""",
                   (state, at if cleared else None, source_id if cleared else None, old["id"]))
        _transition(db, old["id"], source_id, at, state, old["severity"])
