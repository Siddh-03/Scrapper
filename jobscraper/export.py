"""Save results as Excel, CSV or JSON."""

from __future__ import annotations

import csv
import io
import json

from .models import Job

COLUMNS = [
    ("Title", lambda j: j.title),
    ("Company", lambda j: j.company),
    ("Location", lambda j: j.location),
    ("Source", lambda j: j.source),
    ("Posted", lambda j: j.posted),
    ("Email", lambda j: ", ".join(j.emails)),
    ("Phone", lambda j: ", ".join(j.phones)),
    ("Link", lambda j: j.url),
    ("Apply link", lambda j: j.apply_url),
    ("Salary", lambda j: j.salary),
    ("Experience", lambda j: j.experience),
    ("Job type", lambda j: j.job_type),
    ("Remote", lambda j: "Yes" if j.remote else ""),
    ("Employment", lambda j: ", ".join(j.employment)),
    ("Work mode", lambda j: j.work_mode),
    ("Company website", lambda j: j.company_url),
    ("Email source", lambda j: j.contact_source),
    ("Job description", lambda j: j.description),
]


def to_json(jobs: list[Job]) -> bytes:
    return json.dumps([j.to_dict() for j in jobs], ensure_ascii=False, indent=2).encode("utf-8")


def to_csv(jobs: list[Job]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([name for name, _ in COLUMNS])
    for job in jobs:
        writer.writerow([get(job) for _, get in COLUMNS])
    return out.getvalue().encode("utf-8-sig")  # BOM so Excel reads UTF-8


def to_xlsx(jobs: list[Job]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Jobs"
    ws.append([name for name, _ in COLUMNS])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for job in jobs:
        row = []
        for _, get in COLUMNS:
            value = ILLEGAL_CHARACTERS_RE.sub("", str(get(job) or ""))
            if value[:1] in "=+-@":  # never let a cell be read as a formula
                value = "'" + value
            row.append(value[:32000])
        ws.append(row)
    widths = [38, 26, 24, 14, 12, 30, 20, 45, 30, 20, 14, 14, 8, 22, 15, 36, 42, 80]
    for i, width in enumerate(widths):
        ws.column_dimensions[ws.cell(row=1, column=i + 1).column_letter].width = width
    link_cols = [i + 1 for i, (name, _) in enumerate(COLUMNS) if name in ("Link", "Apply link", "Email source", "Company website")]
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=cell.column == len(COLUMNS))
        for col in link_cols:
            cell = row[col - 1]
            if str(cell.value or "").startswith("http"):
                cell.hyperlink = cell.value
                cell.font = Font(color="0563C1", underline="single")
        ws.row_dimensions[row[0].row].height = 60
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


WRITERS = {
    "xlsx": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "csv": (to_csv, "text/csv; charset=utf-8"),
    "json": (to_json, "application/json"),
}


def save(jobs: list[Job], path: str) -> None:
    ext = path.rsplit(".", 1)[-1].lower()
    if ext not in WRITERS:
        raise ValueError("file name must end in .xlsx, .csv or .json")
    with open(path, "wb") as f:
        f.write(WRITERS[ext][0](jobs))
