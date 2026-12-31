"""Create private, inspectable examples from a real MQTT lifecycle replay."""
from pathlib import Path
from tempfile import TemporaryDirectory

from src.diagnostic_validation.reporting import manifest, save_json

from .processor import view
from .stress import lifecycle
from .validation import DIRECTORY


def run():
    output = DIRECTORY / "examples"
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as folder:
        source = Path(folder) / "demo.sqlite3"
        lifecycle(source)
        with view(source) as (db, plans, _):
            rows = db.execute("SELECT id,report FROM investigations ORDER BY id").fetchall()
            for pos, name in [(5, "sustained-sag"), (8, "simultaneous"), (9, "conflict"),
                              (12, "interruption"), (13, "restoration"), (14, "gap")]:
                _, report = rows[pos]
                (output / f"{name}.md").write_text(report, encoding="utf-8", newline="\n")
            timeline = {table: [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                        for table in ("diagnostic_events", "alerts", "transitions")}
            save_json(output / "timeline.json", dict(is_simulated=True, devices=list(plans), **timeline))
    manifest(output)
    print("Saved six simulated investigations and their event and alert history.")


if __name__ == "__main__":
    run()
