"""
Verify CGPA consistency between a form CSV (varies) and the
standard result.csv (fixed).

Primary key: form's scholar-ID column == result.csv 'Roll No'
Compares:    form's CGPA column       == result.csv 'CGPA'

Outputs:
  cgpa_verification.csv   - plain data (CSV cannot carry colour)
  cgpa_verification.xlsx  - same table, colour-coded by Status
"""

from pathlib import Path
from difflib import SequenceMatcher
import re
import sys
import pandas as pd

# =====================================================================
# EDIT THESE THREE FOR EACH NEW FORM CSV
# =====================================================================
FORM_SCHOLAR_ID_COL = "Scholar ID"
FORM_NAME_COL       = "Full Name"
FORM_CGPA_COL       = "Current CGPA (PG)"
# =====================================================================

# --- Other config (rarely changes) -----------------------------------
RESULT_FILE = "result.csv"          # fixed — always this file
OUTPUT_FILE = "cgpa_verification.csv"
XLSX_FILE   = "cgpa_verification.xlsx"

TOL      = 0.01     # anything within this = rounding artifact
EPS      = 1e-9     # float slack so a diff of exactly TOL counts as rounding
MAX_CGPA = 10.0     # anything above this in the form = probably a scale error

NAME_OK_RATIO      = 0.85   # >= this similarity: names agree
NAME_PARTIAL_RATIO = 0.50   # >= this: probably the same person, worth a look

# Exit 1 when anything needs attention (useful if you ever script this).
EXIT_NONZERO_ON_ISSUES = True

# --- Status vocabulary (constants so a typo is a NameError) -----------
S_MISMATCH    = "MISMATCH"
S_ROUNDING    = f"ROUNDING (<={TOL})"
S_NO_FORM     = "No form CGPA"
S_NO_OFFICIAL = "No official CGPA (missing/redacted)"
S_EXACT       = "EXACT MATCH"

STATUS_ORDER = {
    S_MISMATCH:    0,
    S_ROUNDING:    1,
    S_NO_FORM:     2,
    S_NO_OFFICIAL: 3,
    S_EXACT:       4,
}

# Flags are independent of Status — a row can be an EXACT MATCH and still
# be flagged, because the name attached to that roll number is someone else's.
F_DUP   = "DUPLICATE FORM ENTRY"
F_SCALE = "CHECK SCALE"
F_NAME  = "NAME DIFFERS"
F_NAMEP = "NAME PARTIAL"
SERIOUS_FLAGS = {F_DUP, F_SCALE, F_NAME}

# Which columns get the colour fill in the xlsx. Set to None for whole rows.
HIGHLIGHT_COLS = [
    "Form CGPA", "Official CGPA", "Diff (Form-Official)", "Status", "Flags",
]

# Status -> (fill, font, bold)
STATUS_STYLES = {
    S_MISMATCH:    ("FFC7CE", "9C0006", True),   # red
    S_ROUNDING:    ("FFEB9C", "9C6500", False),  # amber
    S_NO_FORM:     ("E4DFEC", "5F497A", False),  # violet-grey
    S_NO_OFFICIAL: ("D9D9D9", "404040", False),  # grey
    S_EXACT:       ("C6EFCE", "006100", False),  # green
}
FLAG_STYLE = ("FFC7CE", "9C0006", True)


# --- Normalisation helpers -------------------------------------------
def norm_id(s: pd.Series) -> pd.Series:
    """
    A roll-number column with one blank cell is read as float, so 12345
    becomes '12345.0' on one side and '12345' on the other and every row
    falls out of the merge. Strip that, plus whitespace and case.
    """
    return (s.astype(str)
             .str.strip()
             .str.replace(r"\.0+$", "", regex=True)
             .str.replace(r"\s+", "", regex=True)
             .str.upper())


def name_key(value) -> str:
    if pd.isna(value):
        return ""
    return re.sub(r"[^a-z]", "", str(value).lower())


def compare_names(form_name, result_name) -> str:
    """Returns "" (fine), F_NAMEP, or F_NAME."""
    a, b = name_key(form_name), name_key(result_name)
    if not a or not b:
        return ""                      # nothing to compare against
    if a == b:
        return ""
    # Token-set containment catches reordering and extra middle names.
    ta = {t for t in re.split(r"\s+", str(form_name).lower()) if len(t) > 2}
    tb = {t for t in re.split(r"\s+", str(result_name).lower()) if len(t) > 2}
    if ta and tb and (ta <= tb or tb <= ta):
        return ""
    ratio = SequenceMatcher(None, a, b).ratio()
    if ratio >= NAME_OK_RATIO:
        return ""
    if ratio >= NAME_PARTIAL_RATIO:
        return F_NAMEP
    return F_NAME


# --- Pipeline ---------------------------------------------------------
def load_data(form_path: Path, result_path: Path):
    # utf-8-sig: form exports often carry a BOM that glues itself to the
    # first column name, so a visibly-correct header fails the check below.
    form = pd.read_csv(form_path, encoding="utf-8-sig")
    result = pd.read_csv(result_path, encoding="utf-8-sig")

    for col in (FORM_SCHOLAR_ID_COL, FORM_NAME_COL, FORM_CGPA_COL):
        if col not in form.columns:
            print(f"\n[!] Column {col!r} not found in {form_path.name}.")
            print("    Columns available in this file:")
            for i, c in enumerate(form.columns, 1):
                print(f"      {i:2d}. {c}")
            print("\n    Fix the constants at the top of this script and rerun.")
            sys.exit(1)

    form = form.rename(columns={
        FORM_SCHOLAR_ID_COL: "_id",
        FORM_NAME_COL:       "_name",
        FORM_CGPA_COL:       "_form_cgpa",
    })[["_id", "_name", "_form_cgpa"]].copy()

    result = result.rename(columns={
        "Roll No": "_id",
        "Name":    "_result_name",
        "CGPA":    "_official_cgpa",
    })[["_id", "_result_name", "_official_cgpa"]].copy()

    form["_id"]   = norm_id(form["_id"])
    result["_id"] = norm_id(result["_id"])

    form["_form_cgpa"] = pd.to_numeric(form["_form_cgpa"], errors="coerce")
    result["_official_cgpa"] = pd.to_numeric(
        result["_official_cgpa"], errors="coerce"
    )

    # result.csv is one row per subject. Convert to numeric BEFORE collapsing:
    # if the CGPA only appears on some of a student's rows, keep="first" can
    # hand back the blank one and the student looks like they have no result.
    conflicts = result.groupby("_id")["_official_cgpa"].nunique(dropna=True)
    conflicts = conflicts[conflicts > 1]
    if len(conflicts):
        print(f"[!] Conflicting official CGPAs in {result_path.name} for "
              f"{len(conflicts)} ID(s) — using the first of each:")
        print("    " + ", ".join(conflicts.index.astype(str)) + "\n")

    result = result.groupby("_id", as_index=False).agg(
        _result_name=("_result_name", "first"),
        _official_cgpa=("_official_cgpa", "first"),   # first() skips NaN
    )

    return form, result


def merge_and_diagnose(form: pd.DataFrame, result: pd.DataFrame) -> pd.DataFrame:
    dupes = form[form["_id"].duplicated(keep=False)]
    if len(dupes):
        print(f"Duplicate scholar IDs in the form ({dupes['_id'].nunique()} ID(s), "
              f"{len(dupes)} rows) — every submission is kept below:")
        print(dupes[["_id", "_name", "_form_cgpa"]].to_string(index=False))
        print()

    merged = form.merge(result, on="_id", how="left", indicator=True)

    print("Merge status:")
    print(merged["_merge"].value_counts(), "\n")

    missing = merged[merged["_merge"] == "left_only"]
    if len(missing):
        print(f"IDs in form but NOT in result.csv ({len(missing)}):")
        print(missing[["_id", "_name", "_form_cgpa"]].to_string(index=False))
        print()

    merged["_dup"] = merged["_id"].duplicated(keep=False)
    return merged.drop(columns=["_merge"])


def classify_row(row: pd.Series) -> str:
    if pd.isna(row["_official_cgpa"]):
        return S_NO_OFFICIAL
    if pd.isna(row["_form_cgpa"]):
        return S_NO_FORM
    if row["Abs Diff"] < EPS:
        return S_EXACT
    if row["Abs Diff"] <= TOL + EPS:   # 8.51-8.50 is 0.010000000000000675
        return S_ROUNDING
    return S_MISMATCH


def flag_row(row: pd.Series) -> str:
    flags = []
    if row["_dup"]:
        flags.append(F_DUP)
    cgpa = row["_form_cgpa"]
    if pd.notna(cgpa) and (cgpa > MAX_CGPA or cgpa < 0):
        flags.append(F_SCALE)          # 85 entered instead of 8.5
    name_flag = compare_names(row["_name"], row["_result_name"])
    if name_flag:
        flags.append(name_flag)
    return "; ".join(flags)


def compare(merged: pd.DataFrame) -> pd.DataFrame:
    merged["Difference"] = merged["_form_cgpa"] - merged["_official_cgpa"]
    merged["Abs Diff"]   = merged["Difference"].abs()
    merged["Status"]     = merged.apply(classify_row, axis=1)
    merged["Flags"]      = merged.apply(flag_row, axis=1)

    print("Overall summary:")
    print(merged["Status"].value_counts().to_string())

    flagged = merged[merged["Flags"] != ""]
    if len(flagged):
        print(f"\nRows carrying a flag: {len(flagged)}")
        for f in (F_DUP, F_SCALE, F_NAME, F_NAMEP):
            n = int(merged["Flags"].str.contains(re.escape(f)).sum())
            if n:
                print(f"  {f}: {n}")

    print(f"\nTotal students compared: {len(merged)}\n")
    return merged


def build_report(merged: pd.DataFrame) -> pd.DataFrame:
    out = merged[[
        "_id", "_name", "_result_name", "_form_cgpa", "_official_cgpa",
        "Difference", "Status", "Flags",
    ]].copy()
    out.columns = [
        "Scholar ID / Roll No", "Name (form)", "Name (result)",
        "Form CGPA", "Official CGPA", "Diff (Form-Official)", "Status", "Flags",
    ]

    # Flagged rows float to the top: a wrong roll number produces a clean
    # CGPA match against somebody else's record, which is worse than a plain
    # mismatch and invisible if it sorts to the bottom with the exact matches.
    serious = merged["Flags"].apply(lambda f: any(s in f for s in SERIOUS_FLAGS))

    out = (out.assign(_f=(~serious).astype(int),
                      _o=out["Status"].map(STATUS_ORDER))
              .sort_values(["_f", "_o", "Scholar ID / Roll No"])
              .drop(columns=["_f", "_o"])
              .reset_index(drop=True))
    return out


def write_excel_report(report: pd.DataFrame, path: Path) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("\n[!] openpyxl not installed — skipped the coloured .xlsx report.")
        print("    Install it with:  pip install openpyxl")
        return

    wb = Workbook()
    ws = wb.active
    ws.title = "CGPA check"

    headers = list(report.columns)
    ws.append(headers)

    base_font = "Arial"
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for cell in ws[1]:
        cell.fill = PatternFill("solid", fgColor="305496")
        cell.font = Font(name=base_font, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border

    status_idx = headers.index("Status")
    flags_idx  = headers.index("Flags")
    target_idx = (list(range(len(headers))) if HIGHLIGHT_COLS is None
                  else [headers.index(c) for c in HIGHLIGHT_COLS if c in headers])

    for values in report.itertuples(index=False, name=None):
        ws.append(["" if pd.isna(v) else v for v in values])
        r = ws.max_row
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = Font(name=base_font)
            cell.border = border

        fill_hex, font_hex, bold = STATUS_STYLES.get(
            values[status_idx], (None, "000000", False)
        )
        if fill_hex:
            for i in target_idx:
                cell = ws.cell(row=r, column=i + 1)
                cell.fill = PatternFill("solid", fgColor=fill_hex)
                cell.font = Font(name=base_font, color=font_hex, bold=bold)

        # Flags override: red regardless of how the CGPA itself compared.
        if values[flags_idx]:
            f_fill, f_font, f_bold = FLAG_STYLE
            cell = ws.cell(row=r, column=flags_idx + 1)
            cell.fill = PatternFill("solid", fgColor=f_fill)
            cell.font = Font(name=base_font, color=f_font, bold=f_bold)

    for i, name in enumerate(headers, start=1):
        letter = get_column_letter(i)
        if name in ("Form CGPA", "Official CGPA"):
            fmt = "0.00"
        elif name == "Diff (Form-Official)":
            fmt = "0.000;[Red]-0.000;-"
        else:
            fmt = None
        widest = max([len(str(name))] +
                     [len(str(v)) for v in report[name].fillna("")])
        ws.column_dimensions[letter].width = min(max(widest + 3, 11), 40)
        if fmt:
            for r in range(2, ws.max_row + 1):
                ws.cell(row=r, column=i).number_format = fmt
                ws.cell(row=r, column=i).alignment = Alignment(horizontal="center")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    legend = wb.create_sheet("Legend")
    legend.append(["Colour", "Status / Flag", "Meaning"])
    for cell in legend[1]:
        cell.font = Font(name=base_font, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="305496")

    rows = [
        (S_MISMATCH, STATUS_STYLES[S_MISMATCH],
         f"Form and official CGPA differ by more than {TOL}"),
        (S_ROUNDING, STATUS_STYLES[S_ROUNDING],
         "Differ, but within the rounding tolerance"),
        (S_NO_FORM, STATUS_STYLES[S_NO_FORM],
         "Form entry was blank or non-numeric"),
        (S_NO_OFFICIAL, STATUS_STYLES[S_NO_OFFICIAL],
         "No CGPA found in result.csv for this ID"),
        (S_EXACT, STATUS_STYLES[S_EXACT],
         "Values are identical"),
        (F_NAME, FLAG_STYLE,
         "Form name and result name look like different people — check the roll number"),
        (F_NAMEP, FLAG_STYLE,
         "Names are similar but not equal (spelling, initials, middle name)"),
        (F_SCALE, FLAG_STYLE,
         f"Form CGPA is outside 0-{MAX_CGPA:g} — likely entered on a different scale"),
        (F_DUP, FLAG_STYLE,
         "This scholar ID submitted the form more than once"),
    ]
    for label, (fill_hex, font_hex, bold), meaning in rows:
        legend.append(["", label, meaning])
        r = legend.max_row
        swatch = legend.cell(row=r, column=1)
        swatch.fill = PatternFill("solid", fgColor=fill_hex)
        swatch.border = border
        for c in (2, 3):
            legend.cell(row=r, column=c).font = Font(
                name=base_font, color=font_hex, bold=bold
            )
    legend.column_dimensions["A"].width = 9
    legend.column_dimensions["B"].width = 36
    legend.column_dimensions["C"].width = 70

    wb.save(path)
    print(f"Saved coloured report -> {path}")


def main() -> None:
    # Usage:
    #   python verify_cgpa.py                      # prompts for form file
    #   python verify_cgpa.py path/to/form.csv     # uses that form file
    base = Path(__file__).parent

    if len(sys.argv) >= 2:
        form_path = Path(sys.argv[1])
    else:
        form_path = Path(input("Path to the form CSV: ").strip())

    result_path = base / RESULT_FILE

    if not form_path.exists():
        sys.exit(f"Form file not found: {form_path}")
    if not result_path.exists():
        sys.exit(f"result.csv not found at: {result_path}")

    print(f"\nForm file  : {form_path}")
    print(f"Result file: {result_path}\n")

    form, result = load_data(form_path, result_path)
    merged = merge_and_diagnose(form, result)
    merged = compare(merged)
    report = build_report(merged)

    with pd.option_context("display.max_rows", None, "display.width", 250):
        print(report.to_string(index=False))

    out_path = base / OUTPUT_FILE
    report.to_csv(out_path, index=False)
    print(f"\nSaved report -> {out_path}")

    write_excel_report(report, base / XLSX_FILE)

    if EXIT_NONZERO_ON_ISSUES:
        needs_attention = (
            (report["Status"] == S_MISMATCH).any() or (report["Flags"] != "").any()
        )
        sys.exit(1 if needs_attention else 0)


if __name__ == "__main__":
    main()
