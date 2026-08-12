"""
Verify CGPA consistency between a form CSV (varies) and the
standard result.csv (fixed).

Primary key: form's scholar-ID column == result.csv 'Roll No'
Compares:    form's CGPA column       == result.csv 'CGPA'
"""

from pathlib import Path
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
TOL         = 0.01                  # anything within this = rounding artifact


# --- Pipeline ---------------------------------------------------------
def load_data(form_path: Path, result_path: Path):
    form = pd.read_csv(form_path)
    result = pd.read_csv(result_path)

    # Sanity check: fail loudly with a helpful message if a column
    # name at the top of the file doesn't actually exist in the CSV.
    for col in (FORM_SCHOLAR_ID_COL, FORM_NAME_COL, FORM_CGPA_COL):
        if col not in form.columns:
            print(f"\n[!] Column {col!r} not found in {form_path.name}.")
            print("    Columns available in this file:")
            for i, c in enumerate(form.columns, 1):
                print(f"      {i:2d}. {c}")
            print("\n    Fix the constants at the top of this script and rerun.")
            sys.exit(1)

    # Standardize form to internal names so the rest of the code
    # doesn't care what the source file called things.
    form = form.rename(columns={
        FORM_SCHOLAR_ID_COL: "_id",
        FORM_NAME_COL:       "_name",
        FORM_CGPA_COL:       "_form_cgpa",
    })[["_id", "_name", "_form_cgpa"]].copy()

    # result.csv has fixed columns: Roll No, Name, CGPA (+ others)
    result = result.rename(columns={
        "Roll No": "_id",
        "Name":    "_result_name",
        "CGPA":    "_official_cgpa_raw",
    })[["_id", "_result_name", "_official_cgpa_raw"]].copy()

    # result.csv has one row per subject — dedupe to one row per student
    result = result.drop_duplicates(subset=["_id"])
    result["_official_cgpa"] = pd.to_numeric(
        result["_official_cgpa_raw"], errors="coerce"
    )

    # Match IDs as strings (handles whitespace / dtype quirks)
    form["_id"]   = form["_id"].astype(str).str.strip()
    result["_id"] = result["_id"].astype(str).str.strip()

    # Form CGPA -> numeric
    form["_form_cgpa"] = pd.to_numeric(form["_form_cgpa"], errors="coerce")

    return form, result


def merge_and_diagnose(form: pd.DataFrame, result: pd.DataFrame) -> pd.DataFrame:
    merged = form.merge(result, on="_id", how="left", indicator=True)

    print("Merge status:")
    print(merged["_merge"].value_counts(), "\n")

    missing = merged[merged["_merge"] == "left_only"]
    if len(missing):
        print(f"IDs in form but NOT in result.csv ({len(missing)}):")
        print(missing[["_id", "_name", "_form_cgpa"]].to_string(index=False))
        print()

    return merged.drop(columns=["_merge"])


def classify_row(row: pd.Series) -> str:
    if pd.isna(row["_official_cgpa"]):
        return "No official CGPA (missing/redacted)"
    if pd.isna(row["_form_cgpa"]):
        return "No form CGPA"
    if row["Abs Diff"] < 1e-9:
        return "EXACT MATCH"
    if row["Abs Diff"] <= TOL:
        return f"ROUNDING (<={TOL})"
    return "MISMATCH"


def compare(merged: pd.DataFrame) -> pd.DataFrame:
    merged["Difference"] = merged["_form_cgpa"] - merged["_official_cgpa"]
    merged["Abs Diff"]   = merged["Difference"].abs()
    merged["Status"]     = merged.apply(classify_row, axis=1)

    print("Overall summary:")
    print(merged["Status"].value_counts().to_string())
    print(f"\nTotal students compared: {len(merged)}\n")
    return merged


def build_report(merged: pd.DataFrame) -> pd.DataFrame:
    out = merged[[
        "_id", "_name", "_form_cgpa", "_official_cgpa", "Difference", "Status",
    ]].copy()
    out.columns = [
        "Scholar ID / Roll No", "Name",
        "Form CGPA", "Official CGPA", "Diff (Form-Official)", "Status",
    ]

    order = {
        "MISMATCH": 0,
        f"ROUNDING (<={TOL})": 1,
        "No form CGPA": 2,
        "No official CGPA (missing/redacted)": 3,
        "EXACT MATCH": 4,
    }
    out = (out.assign(_o=out["Status"].map(order))
              .sort_values(["_o", "Scholar ID / Roll No"])
              .drop(columns=["_o"])
              .reset_index(drop=True))
    return out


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

    with pd.option_context("display.max_rows", None, "display.width", 200):
        print(report.to_string(index=False))

    out_path = base / OUTPUT_FILE
    report.to_csv(out_path, index=False)
    print(f"\nSaved report -> {out_path}")


if __name__ == "__main__":
    main()