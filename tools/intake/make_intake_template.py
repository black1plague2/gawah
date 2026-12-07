"""Make the blank intake workbook Garv fills in after a site visit.

    python tools/intake/make_intake_template.py            # writes tools/intake/intake-template.xlsx
    python tools/intake/make_intake_template.py out.xlsx   # or somewhere else

Then convert the filled workbook with tools/intake_to_pack.py. Each sheet: row 1 = instructions,
row 2 = headers, row 3 = one grey EXAMPLE row (delete it), real data from row 3 down.
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
# Every starter template in the server folder, so the dropdown never goes stale when templates are added.
TEMPLATE_IDS = sorted(p.stem for p in (HERE.parents[1] / "server" / "studio" / "templates").glob("*.json"))
FIELD_TYPES = ["number", "text", "choice", "yes_no", "photo", "qr"]
ROLES = ["worker", "supervisor"]
YES_NO = ["yes", "no"]
OPS = ["outside", "above", "below", "is", "is_not"]
EXAMPLE = "EXAMPLE – delete"
LAST_ROW = 500  # dropdowns and widths cover rows 3 to here

# sheet name -> (instruction, [(header, width)], example row)
SHEETS = {
    "Factory": (
        "ONE row only. The factory's name, its Hindi name, and shifts as a comma list (A,B,C). "
        "Audio consent: yes only if the owner agreed to keep voice recordings. / एक ही पंक्ति भरें।",
        [("Factory name", 26), ("Hindi name", 26), ("Shifts (comma list)", 18), ("Audio consent (yes/no)", 20),
         ("Keep data days", 14), ("Note", 18)],
        ["Shree Plastics", "श्री प्लास्टिक्स", "A,B,C", "no", 30, EXAMPLE]),
    "Stations": (
        "One row per station (a place with a QR sticker). Id: small letters, digits, - or _ (press-1). "
        "Machines: comma list; add =Hindi name if you want (Press 1A=प्रेस 1A). Registers: ids from the Registers sheet, comma list.",
        [("Station id", 14), ("Name", 22), ("Hindi name", 22), ("Machines (comma list)", 34),
         ("Registers (comma list)", 30), ("Note", 18)],
        ["press-1", "Press 1", "प्रेस 1", "Press 1A, Press 1B", "moulding_log", EXAMPLE]),
    "Registers": (
        "One row per register (paper book) to go digital. Register id: small letters/digits/_ (moulding_log). "
        "Template: pick the closest of our 6. Name = what the factory calls it. / सबसे नज़दीकी टेम्पलेट चुनें।",
        [("Register id", 20), ("Template", 20), ("Name", 26), ("Hindi name", 26), ("Note", 18)],
        ["moulding_log", "production", "Moulding log", "मोल्डिंग रजिस्टर", EXAMPLE]),
    "Fields": (
        "One row per column of the paper register that differs from the template. Field key: pick an existing template "
        "field key to CHANGE it, or write new to ADD a column (then give New field key, or leave it and we make one from the label). "
        "Min/max here are hard limits (a reading outside is refused). Spoken words and choices: comma lists. "
        "Dial photo checks are not set here; note them and ask Garv.",
        [("Register id", 18), ("Field key or new", 18), ("New field key", 16), ("Label EN", 24), ("Label HI", 24),
         ("Type", 11), ("Unit", 9), ("Min", 8), ("Max", 8), ("Required (yes/no)", 12), ("Extra spoken words", 28),
         ("Choices (choice type)", 28), ("Note", 18)],
        ["moulding_log", "temperature_c", "", "Barrel temp", "बैरल तापमान", "number", "°C", 0, 400, "yes",
         "barrel, बैरल", "", EXAMPLE]),
    "Limits": (
        "One row per normal-range rule. Rule id: an existing template rule id to CHANGE it, or a new id to ADD one. "
        "Min and max are the OK range: both = outside; only max = above; only min = below. "
        "For yes/no or choice rules fill Op (is / is_not) and Value instead. Messages are what the supervisor reads.",
        [("Register id", 18), ("Rule id", 22), ("Field key", 18), ("Min", 8), ("Max", 8), ("Message EN", 34),
         ("Message HI", 34), ("Op (optional)", 12), ("Value (is/is_not)", 14), ("Note", 18)],
        ["moulding_log", "temp_out_of_limit", "temperature_c", 210, 240, "Barrel temp outside 210-240 °C",
         "बैरल तापमान 210-240 से बाहर", "", "", EXAMPLE]),
    "People": (
        "One row per person. Worker: name only (PINs are made later, never write them here). "
        "Supervisor: name and email (they set their own password).",
        [("Role", 14), ("Name", 24), ("Email (supervisor)", 32), ("Note", 18)],
        ["worker", "Ramesh", "", EXAMPLE]),
    "Words": (
        "How the floor really says things. Register id, the field, the exact value (a machine name or a choice) and the phrase "
        "the worker says (pehla press). Use Hindi or Roman letters, as they speak.",
        [("Register id", 18), ("Field key", 18), ("Value", 22), ("Phrase (as spoken)", 28), ("Note", 18)],
        ["moulding_log", "machine", "Press 1A", "pehla press", EXAMPLE]),
}


def _list(ws, formula, col, headers_len):
    dv = DataValidation(type="list", formula1=formula, allow_blank=True, showErrorMessage=True,
                        errorTitle="Pick from the list", error="Please choose a value from the dropdown.")
    ws.add_data_validation(dv)
    letter = get_column_letter(col)
    dv.add(f"{letter}3:{letter}{LAST_ROW}")


def build(path: Path) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    grey = Font(italic=True, color="808080")
    head = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="1F4E78")
    note_fill = PatternFill("solid", fgColor="FFF2CC")
    for name, (instruction, cols, example) in SHEETS.items():
        ws = wb.create_sheet(name)
        ws.cell(1, 1, instruction).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(1, 1).fill = note_fill
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(cols))
        ws.row_dimensions[1].height = 62
        for i, (header, width) in enumerate(cols, start=1):
            c = ws.cell(2, i, header)
            c.font, c.fill = head, head_fill
            c.alignment = Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.row_dimensions[2].height = 32
        for i, value in enumerate(example, start=1):
            c = ws.cell(3, i, value)
            c.font = grey
        ws.freeze_panes = "A3"
        headers = [h for h, _ in cols]

        def col(label):
            return headers.index(label) + 1

        reg_range = "=Registers!$A$3:$A$60"
        if name == "Factory":
            _list(ws, '"yes,no"', col("Audio consent (yes/no)"), len(cols))
        elif name == "Registers":
            # Excel caps an inline list at 255 characters, so the template ids live on a hidden sheet.
            _list(ws, f"Lists!$A$1:$A${len(TEMPLATE_IDS)}", col("Template"), len(cols))
        elif name == "Fields":
            _list(ws, reg_range, col("Register id"), len(cols))
            _list(ws, '"' + ",".join(FIELD_TYPES) + '"', col("Type"), len(cols))
            _list(ws, '"yes,no"', col("Required (yes/no)"), len(cols))
        elif name == "Limits":
            _list(ws, reg_range, col("Register id"), len(cols))
            _list(ws, '"' + ",".join(OPS) + '"', col("Op (optional)"), len(cols))
        elif name == "People":
            _list(ws, '"' + ",".join(ROLES) + '"', col("Role"), len(cols))
        elif name == "Words":
            _list(ws, reg_range, col("Register id"), len(cols))
    lists = wb.create_sheet("Lists")
    for i, tid in enumerate(TEMPLATE_IDS, start=1):
        lists.cell(i, 1, tid)
    lists.sheet_state = "hidden"
    wb.save(path)
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "intake-template.xlsx"
    print(f"wrote {build(out)}")
