# CGPA Verification

A small Python utility that cross-checks CGPA values declared on internship /
application forms against the official result sheet, so you can catch
under-reported, over-reported, or stale CGPA entries before they go anywhere.

- **Form CSV** — varies per drive (Resmed, Google, etc.); column names change.
- **`result.csv`** — the fixed official result sheet with `Roll No`, `Name`, `CGPA`.
- **Primary key** — form's scholar-ID column matched against `result.csv → Roll No`.
- **Compared** — form's CGPA column against `result.csv → CGPA`.

Beyond the CGPA comparison itself, the script also cross-checks the **name**
attached to each roll number. A mistyped scholar ID matches cleanly against
somebody else's record and produces a perfect-looking `EXACT MATCH`, so the
name check is usually what catches the more serious errors.

## Requirements

- Python 3.9+
- `pandas`
- `openpyxl` — optional; needed only for the coloured `.xlsx` report. Without
  it the script still runs and still writes the CSV, printing a one-line note.

## Setup

Clone or copy the project into a folder, then:

```bash
cd cgpa-verification

# create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate           # on macOS/Linux
# .venv\Scripts\activate            # on Windows

# install dependencies
pip install pandas openpyxl
```

Optionally freeze the versions:

```bash
pip freeze > requirements.txt
```

## Project structure

```
cgpa-verification/
├── verify_cgpa.py            # the script
├── result.csv                # official result sheet (fixed schema)
├── <form_file>.csv           # form responses (varies per drive)
├── cgpa_verification.csv     # generated report — plain data
├── cgpa_verification.xlsx    # generated report — colour-coded, with legend
└── README.md
```

Both reports contain exactly the same rows. CSV is plain text and cannot carry
formatting, so the colours live only in the `.xlsx`; keep the CSV for diffing,
scripting, or importing elsewhere.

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

The script prints a summary and full report to the terminal, then writes both
`cgpa_verification.csv` and `cgpa_verification.xlsx` into the project folder.

### Exit code

With `EXIT_NONZERO_ON_ISSUES = True` (the default), the script exits `1`
whenever anything needs attention — any `MISMATCH`, or any flagged row — and
`0` on a completely clean run. This is invisible in normal terminal use and
makes the script usable as a gate in a batch file or CI step. Set the constant
to `False` if a non-zero exit is inconvenient for you.

## What the report shows

The report has two independent verdict columns.

**Status** — the CGPA comparison, one value per row:

| Status                                | Meaning                                              |
| ------------------------------------- | ---------------------------------------------------- |
| `EXACT MATCH`                         | Form CGPA and official CGPA are identical.           |
| `ROUNDING (<=0.01)`                   | Difference is within the rounding tolerance (`TOL`). |
| `MISMATCH`                            | Difference exceeds tolerance — worth flagging.       |
| `No form CGPA`                        | Form entry was blank or non-numeric.                 |
| `No official CGPA (missing/redacted)` | Result sheet has no numeric CGPA for this roll no.   |

**Flags** — everything else, independent of Status, semicolon-separated when a
row earns more than one:

| Flag                   | Meaning                                                                 |
| ---------------------- | ----------------------------------------------------------------------- |
| `NAME DIFFERS`         | Form name and result name look like different people — check the roll number. |
| `NAME PARTIAL`         | Names are similar but not equal (spelling, initials, extra middle name). |
| `CHECK SCALE`          | Form CGPA falls outside `0–MAX_CGPA` — e.g. `85` entered instead of `8.5`. |
| `DUPLICATE FORM ENTRY` | This scholar ID submitted the form more than once.                       |

Keeping these separate matters: a row can be an `EXACT MATCH` **and** carry
`NAME DIFFERS`, which is the wrong-roll-number case. Folding it into Status
would have thrown away the CGPA verdict.

Sorting puts flagged rows at the very top, then mismatches, then everything
else — so whatever actually needs a human is in the first screenful.

Example output:

```
Duplicate scholar IDs in the form (1 ID(s), 2 rows) — every submission is kept below:
    _id     _name  _form_cgpa
2522111 Ananya A.        7.80
2522111 Ananya A.        7.82

Overall summary:
Status
MISMATCH                               3
EXACT MATCH                           29
ROUNDING (<=0.01)                      2

Rows carrying a flag: 4
  DUPLICATE FORM ENTRY: 2
  CHECK SCALE: 1
  NAME DIFFERS: 1

Scholar ID / Roll No  Name (form)   Name (result)   Form CGPA  Official CGPA   Diff   Status       Flags
             2522119  Abhinav K.    Abhinav K.          87.00           8.70  78.30   MISMATCH     CHECK SCALE
             2522120  Shakir H.C.   Mitali C.            7.03           7.03   0.00   EXACT MATCH  NAME DIFFERS
             ...
```

### The `.xlsx` report

Same table, with each row's `Form CGPA`, `Official CGPA`, `Diff`, `Status` and
`Flags` cells filled according to its status — red for mismatches, amber for
rounding, green for exact matches, grey for missing data. Any non-empty
`Flags` cell is red regardless of the row's status. The sheet ships with frozen
headers, an autofilter, and a **Legend** tab explaining every colour, so it can
be forwarded to someone who has never seen the script.

To colour whole rows instead of just the verdict columns, set
`HIGHLIGHT_COLS = None`. To change the palette, edit `STATUS_STYLES` — each
entry is `(fill hex, font hex, bold)`.

## Tuning

All knobs live at the top of the script.

```python
TOL      = 0.01   # differences at or below this are rounding, not errors
MAX_CGPA = 10.0   # form CGPA above this earns a CHECK SCALE flag

NAME_OK_RATIO      = 0.85   # >= this similarity: names agree, no flag
NAME_PARTIAL_RATIO = 0.50   # >= this: NAME PARTIAL; below it: NAME DIFFERS
```

- `TOL = 0.0` — flag every non-exact match as a mismatch.
- `TOL = 0.05` — be lenient; only flag larger discrepancies.
- Raise `NAME_OK_RATIO` if wrong-person matches are slipping through; lower it
  (or lower `NAME_PARTIAL_RATIO`) if a data set full of initials and
  inconsistent middle names is generating noise.

Name matching is not strict equality, which would flag half the sheet. It tries
normalised equality first, then token-set containment — so *Amit Roy* vs *Amit
Kumar Roy* passes — and only then falls back to a similarity ratio.

## Robustness notes

Things the script handles quietly, worth knowing about because each one used to
produce a silently wrong answer rather than a loud failure:

- **Scholar IDs are normalised before matching.** A roll-number column with one
  blank cell is read by pandas as float, so `2522111` becomes `"2522111.0"` on
  one side and `"2522111"` on the other, and *every* row falls out of the merge.
  Trailing `.0`, whitespace and case are stripped from both sides.
- **`result.csv` is converted to numbers before being collapsed to one row per
  student.** Where the CGPA appears on only some of a student's subject rows,
  taking the first row blindly can hand back the blank one and report a real
  student as having no result.
- **Conflicting official CGPAs are reported.** If `result.csv` lists more than
  one distinct CGPA for the same roll number, the script prints a warning naming
  those IDs and uses the first. If that warning ever fires on real data,
  investigate it rather than trusting the output.
- **Duplicate form submissions are kept, not dropped.** Every submission appears,
  each flagged `DUPLICATE FORM ENTRY`. You decide which is authoritative.
- **The tolerance boundary is float-safe.** `8.51 - 8.50` evaluates to
  `0.010000000000000675`, which a naive `<= TOL` would push into `MISMATCH`.
- **Files are read as `utf-8-sig`.** Form exports often carry a byte-order mark
  that attaches itself to the first column name, causing a "column not found"
  error for a header that is visibly right there.

## Common issues

**"Column 'X' not found in \<form\>.csv"**
The constant at the top of the script doesn't match the actual header
in the form CSV. The script prints all available column names in the
file — copy the right one into the constant and rerun.

**"Form file not found" / "result.csv not found"**
Make sure both files are in the project folder (or pass a full path).

**IDs in form but not in result.csv**
The script prints these separately at the start of the run. Usually
this means the student wasn't in the semester the result sheet covers,
or someone typed their roll number wrong on the form. If *every* row lands
here, the two files' ID columns are formatted differently in a way
normalisation didn't catch — print a few values from each side and compare.

**"openpyxl not installed — skipped the coloured .xlsx report"**
Run `pip install openpyxl`. The CSV report is unaffected.

**`REDACTED` or blank values in `result.csv → CGPA`**
Handled — those rows show up as `No official CGPA (missing/redacted)`
in the report and don't crash the comparison.

**The script "fails" with exit code 1 but the output looks fine**
That's `EXIT_NONZERO_ON_ISSUES` doing its job: mismatches or flags were found.
Set it to `False` to always exit `0`.

## Extending it

The pipeline is split into small functions (`load_data`, `merge_and_diagnose`,
`compare`, `build_report`, `write_excel_report`) so you can drop in new checks
without touching the rest. New verdicts go in `classify_row`; new flags go in
`flag_row` and get a constant beside `F_DUP` and friends — add it to
`SERIOUS_FLAGS` if it should sort to the top, and to the legend rows in
`write_excel_report` so the `.xlsx` documents itself. Some easy additions:

- Flag anyone whose form CGPA is `>0.5` higher than the official CGPA
  (inflation is the direction that usually matters).
- Compare `10th Percentage` / `12th Percentage` against another source.
- Emit a second CSV with just the mismatched and flagged rows, ready to email.
