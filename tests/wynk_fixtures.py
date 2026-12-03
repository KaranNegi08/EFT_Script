"""Create isolated runtime inputs without any client expected-output worksheets."""

import csv

from openpyxl import Workbook

from eft_telemedia.wynk_schema import WYNK_REQUIRED_COLUMNS


def build_wynk_source_record(**changes):
    """Create a source record with deliberately distinct source and mapped fields.

    Include leading-zero account, reference and reconciliation identifiers.
    Supply source LOB as an entity rather than the Wynk business label.
    Allow tests to isolate eligibility, arithmetic and mapping edge cases.
    """
    row = dict.fromkeys(WYNK_REQUIRED_COLUMNS, "")
    row.update(
        {
            "LOB": "Xtelify Ltd",
            "Bank Name": "Original Bank",
            "Bank BU Code": "00837",
            "Bank GL Code": "2413404",
            "Account Number": "000123456",
            "Currency": "INR",
            "Tran Date": "24-Nov-2026",
            "Segregation Date": "25-Nov-2026",
            "Particulars": "Original narration",
            "Reference No": "00012345678901234567",
            "Debit Amount": "0",
            "Credit Amount": "100.1250",
            "Mode": "EFT-AES",
            "Sub Circle Name": "Wynk",
            "Bank Circle Name": "Original Circle",
            "UniCodeIdentifier": "000000123456",
        }
    )
    return row | changes


def write_wynk_source_csv(path, records):
    """Write only raw consolidated transaction inputs for an isolated test.

    Use the production-required source fields and preserve all text values.
    Leave the fixture independent of client files and shared project inputs.
    Keep identifiers untouched while emitting standard UTF-8 CSV data.
    """
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(WYNK_REQUIRED_COLUMNS))
        writer.writeheader()
        writer.writerows(records)


def write_wynk_runtime_master(
    path, children=None, mode="EFT", account="000123456", posting_gl=2452015
):
    """Build actual mapping tables without cached formula or output dependencies.

    Place child fields at different positions from the client workbook.
    Include two currencies for the same GL to require currency disambiguation.
    Keep the posting GL and mapped account labels independently configurable.
    """
    workbook = Workbook()
    child = workbook.active
    child.title = "Child Master"
    child.append(["GL Code", "C. CODE", "FX External Account No"])
    for row in (
        children
        if children is not None
        else [(2413404, "INR", "CHILD-INR"), (2413404, "USD", "CHILD-USD")]
    ):
        child.append(row)
    mapping = workbook.create_sheet("Mode&GL")
    mapping.append(
        ["Mode ", "GL", None, None, None, None, None, "Account NO", "Bank Name", "Circle", "LOB"]
    )
    mapping.append(
        [
            mode,
            posting_gl,
            None,
            None,
            None,
            None,
            None,
            account,
            "Mapped-Wynk",
            "Mapped Circle",
            "Mapped LOB",
        ]
    )
    workbook.save(path)
    workbook.close()
