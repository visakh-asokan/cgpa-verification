# CGPA Verification

A small Python utility that cross-checks CGPA values declared on internship /
application forms against the official result sheet, so you can catch
under-reported, over-reported, or stale CGPA entries before they go anywhere.

- **Form CSV** — varies per drive (Resmed, Google, etc.); column names change.
- **`result.csv`** — the fixed official result sheet with `Roll No`, `Name`, `CGPA`.
- **Primary key** — form's scholar-ID column matched against `result.csv → Roll No`.
- **Compared** — form's CGPA column against `result.csv → CGPA`.

## Requirements

- Python 3.9+ (any recent version works; the script uses `list[str]`-style type hints only in comments, so older versions are fine too)
- `pandas`

## Setup

Clone or copy the project into a folder, then:

```bash
cd cgpa-verification

# create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate           # on macOS/Linux
# .venv\Scripts\activate            # on Windows

# install dependencies
pip install pandas
```

Optionally freeze the versions:

```bash
pip freeze > requirements.txt
```

## Project structure

```
cgpa-verification/
├── verify_cgpa.py           # the script
├── result.csv               # official result sheet (fixed schema)
├── <form_file>.csv          # form responses (varies per drive)
├── cgpa_verification.csv    # generated report (after running)
└── README.md
```

## Configuring for a new form

Every form CSV names its columns differently. Open the form file, note
the headers for **scholar ID**, **name**, and **CGPA**, then edit the
three constants near the top of `verify_cgpa.py`:

```python
# =====================================================================
# EDIT THESE THREE FOR EACH NEW FORM CSV
# =====================================================================
FORM_SCHOLAR_ID_COL = "Scholar ID"
FORM_NAME_COL       = "Full Name"
FORM_CGPA_COL       = "Current CGPA (PG)"
# =====================================================================
```

`result.csv` is treated as fixed — its columns are hardcoded to
`Roll No`, `Name`, and `CGPA`.

## Running it

Either pass the form filename as an argument:

```bash
python verify_cgpa.py Resmed_form_responses.csv
```

Or run without arguments and let it prompt you:

```bash
python verify_cgpa.py
# Path to the form CSV: <type or paste path here>
```

The script prints a summary and full report to the terminal, and also
writes `cgpa_verification.csv` in the project folder.

## What the report shows

Each student is classified into one of these statuses:

| Status                          | Meaning                                                    |
| ------------------------------- | ---------------------------------------------------------- |
| `EXACT MATCH`                   | Form CGPA and official CGPA are identical.                 |
| `ROUNDING (<=0.01)`             | Difference is within the rounding tolerance (`TOL`).       |
| `MISMATCH`                      | Difference exceeds tolerance — worth flagging.             |
| `No form CGPA`                  | Form entry was blank or non-numeric.                       |
| `No official CGPA (missing/redacted)` | Result sheet has no numeric CGPA for this roll no.   |

Rows are sorted with mismatches first, so the entries that actually
need attention are at the top.

Example output:

```
Overall summary:
EXACT MATCH         29
MISMATCH             3
ROUNDING (<=0.01)    2

Scholar ID / Roll No     Name                       Form CGPA  Official CGPA  Diff    Status
2522111                  Ananya Anindita                 7.80           7.82  -0.02   MISMATCH
2522119                  Joshi Abhinav Krishna           8.70           8.71  -0.01   MISMATCH
2522120                  Shakir Hussain Choudhury        7.00           7.03  -0.03   MISMATCH
...
```

## Tuning tolerance

The rounding threshold lives at the top of the script:

```python
TOL = 0.01
```

- `TOL = 0.01` — treat differences of 0.01 or less as harmless rounding.
- `TOL = 0.0`  — flag every non-exact match as a mismatch.
- `TOL = 0.05` — be lenient; only flag larger discrepancies.

## Common issues

**"Column 'X' not found in <form>.csv"**
The constant at the top of the script doesn't match the actual header
in the form CSV. The script prints all available column names in the
file — copy the right one into the constant and rerun.

**"Form file not found" / "result.csv not found"**
Make sure both files are in the project folder (or pass a full path).

**IDs in form but not in result.csv**
The script prints these separately at the start of the run. Usually
this means the student wasn't in the semester the result sheet covers,
or someone typed their roll number wrong on the form.

**`REDACTED` or blank values in `result.csv → CGPA`**
Handled — those rows show up as `No official CGPA (missing/redacted)`
in the report and don't crash the comparison.

## Extending it

The pipeline is split into small functions (`load_data`,
`merge_and_diagnose`, `compare`, `build_report`) so you can drop in new
checks without touching the rest. Some easy additions:

- Flag anyone whose form CGPA is `>0.5` lower than the official CGPA.
- Compare `10th Percentage` / `12th Percentage` against another source.
- Emit a second CSV with just the mismatched rows, ready to email.
