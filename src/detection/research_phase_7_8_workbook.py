"""Build the aggregate evaluation workbook from verified CSV exports only."""
import csv
import hashlib
import json
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as col

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/ml-research/phase-7-8-evaluation"
SHEETS = {
    "coverage": "Panel eligibility, retained components and proxy prevalence",
    "acceptance": "Frozen confirmation checks · every applicable check must pass",
    "metrics": "All three models at the original cutoffs and matched recall",
    "intervals": "Paired 95% intervals · model minus reference unless absolute",
    "budgets": "Proxy positives found within each ranked inspection budget",
    "robustness": "Artificial calendar deletions · changes from the same intact model",
    "subgroups": "Original subgroup memberships held fixed across all deletions",
    "matched": "Archived test sets · matched IDs only, intact inputs",
    "matched_intervals": "Matched 95% intervals · model minus archived baseline unless absolute",
}


def convert(s):
    if s == "":
        return None
    if s in ("True", "False"):
        return s == "True"
    try:
        return int(s) if s.isdigit() else float(s)
    except ValueError:
        return s


def sheet(wb, title, heading, fields, rows):
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 85
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:4"
    ws.sheet_properties.tabColor = "147D73" if title in ("Summary", "Acceptance") else "315470"
    for r, line, color in [
            (1, "GRIDGUARD AI     /     7.8     •     " + heading, "142C44"),
            (2, "Retrospective proxy flags only     /     clean = intact scenario or clean blend     /     rocket = MiniROCKET     /     robust = gap-trained blend", "315470")]:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(fields))
        cell = ws.cell(r, 1, "   " + line)
        cell.fill = PatternFill("solid", fgColor=color)
        cell.font = Font(name="Calibri", size=15 if r == 1 else 11, bold=r == 1, color="FFFFFF")
        cell.alignment = Alignment(vertical="center")
        ws.row_dimensions[r].height = 34 if r == 1 else 24
    ws.row_dimensions[3].height = 6
    ws.row_dimensions[4].height = 34
    for j, label in enumerate(fields, 1):
        cell = ws.cell(4, j, label.replace("_", " "))
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="147D73")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[col(j)].width = min(34, max(14, len(label)+4,
            max((len(str(r[j-1]))+3 for r in rows if isinstance(r[j-1], str)), default=0)))
    for i, row in enumerate(rows, 5):
        for j, value in enumerate(row, 1):
            cell = ws.cell(i, j, value)
            if isinstance(value, bool):
                cell.fill = PatternFill("solid", fgColor="CEF0E5" if value else "FFDCCF")
            elif i % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="EEF4F7")
            if isinstance(value, float):
                cell.number_format = "0.00000" if fields[j-1] not in (
                    "p50", "p100", "p500", "fraction", "prevalence", "precision",
                    "recall", "false_positive_rate") else "0.00%"
    ws.auto_filter.ref = f"A4:{col(len(fields))}{4+len(rows)}"
    ws.freeze_panes = "C5"
    return ws


def build():
    manifest = json.loads((OUT / "verification.json").read_text())
    tables = {}
    for key in SHEETS:
        path = OUT / (key + ".csv")
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest["sha256"][path.relative_to(ROOT).as_posix()]:
            raise ValueError("Changed export " + key)
        with path.open(newline="", encoding="utf-8") as stream:
            table = csv.DictReader(stream)
            tables[key] = list(table)
    wb = Workbook()
    wb.remove(wb.active)
    rows = []
    for r in tables["metrics"]:
        if r["scenario"] != "clean":
            continue
        flag = next(c["decision"] for c in tables["coverage"] if c["track"] == r["track"])
        related = [x for x in tables["metrics"] if x["track"] == r["track"] and x["model"] == r["model"]]
        stress = next(x for x in related if x["scenario"] == "recent90")
        rows.append([r["track"], r["model"], flag, *[convert(r[k]) for k in
            ("n", "positives", "ap", "roc", "f1", "p100", "p500", "false_positives")],
            convert(stress["ap"]), convert(stress["false_positives"])])
    summary = sheet(wb, "Summary", "Intact histories and simulated 90-day gaps",
                    ["track", "model", "track_decision", "n", "positives", "AP", "ROC-AUC", "F1",
                     "p100", "p500", "FP", "gap_AP", "gap_FP"], rows)
    for i in ("F", "L"):
        summary.conditional_formatting.add(f"{i}5:{i}{len(rows)+4}",
            DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color="83C8BC"))
    for key, values in tables.items():
        fields = [k for k in values[0] if k != "matched_id_sha256"]
        sheet(wb, key.replace("_", " ").capitalize(), SHEETS[key], fields,
              [[convert(r[k]) for k in fields] for r in values])
    target = OUT / "GridGuard_Phase_7_8.xlsx"
    wb.save(target)
    check = load_workbook(target, read_only=True)
    if [ws.max_row-4 for ws in check] != [15, *map(len, tables.values())]:
        raise ValueError("Workbook row loss")
    print(target.name, "verified", check.sheetnames)
    check.close()


if __name__ == "__main__":
    build()
