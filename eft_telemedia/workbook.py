"""Create the thirteen-column Excel output from selected BRS records."""

import secrets
from decimal import Decimal, InvalidOperation

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .schema import AMOUNT_COLUMNS, BUSINESS_LABELS, COLUMN_SOURCES, OUTPUT_COLUMNS
from .source_reader import normalize_selection_label


def generate_provisional_workbook_id():
    """Generate the temporary six-digit identifier for one workbook.

    Repeat this number on every exported transaction in that workbook.
    Do not treat random values as globally unique or stable on reruns.
    Replace this provisional policy when the client confirms the formula.
    """
    return str(100000 + secrets.randbelow(900000))


def parse_export_amount(value):
    """Convert a supplied amount without applying new rounding rules.

    Preserve an empty source amount as an empty Excel cell.
    Reject malformed and nonfinite values instead of exporting false totals.
    Return a Decimal so the writer can create a numeric amount cell.
    """
    if not value.strip():
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f"Invalid selected transaction amount: {value!r}") from error
    if not amount.is_finite():
        raise ValueError(f"Nonfinite selected transaction amount: {value!r}")
    return amount


def project_output_value(column, record, workbook_id):
    """Resolve one output field using the code-defined mapping.

    Populate the shared provisional Id without regenerating source UTRs.
    Use canonical Business labels and preserve all other source strings.
    Parse only amount fields into numbers while retaining source blanks.
    """
    if column == "Id":
        return workbook_id
    value = record[COLUMN_SOURCES[column]]
    if column == "Business":
        return BUSINESS_LABELS[normalize_selection_label(value)]
    return parse_export_amount(value) if column in AMOUNT_COLUMNS else value


def format_transaction_cell(cell, column):
    """Keep identifiers literal and amount cells in plain decimal notation.

    Force textual fields to Excel strings, including leading equals signs.
    Preserve account and reference leading zeros using the text number format.
    Retain supplied decimal places without scientific amount formatting.
    """
    if column in AMOUNT_COLUMNS:
        places = max(0, -cell.value.as_tuple().exponent) if cell.value is not None else 0
        cell.number_format = "0" + ("." + "0" * places if places else "")
    else:
        cell.data_type = "s"
        cell.number_format = "@"


def append_transaction_row(sheet, record, workbook_id):
    """Append one source transaction in the agreed output column order.

    Reuse the workbook Id and project every field through the shared mapping.
    Preserve narration, dates and references without editing their contents.
    Apply explicit types so Excel does not reinterpret identifier strings.
    """
    sheet.append([project_output_value(c, record, workbook_id) for c in OUTPUT_COLUMNS])
    for cell, column in zip(sheet[sheet.max_row], OUTPUT_COLUMNS, strict=True):
        format_transaction_cell(cell, column)


def format_output_sheet(sheet):
    """Apply a readable worksheet layout without changing the output contract.

    Keep a single named header row and freeze it while scrolling.
    Add an Excel filter and widths appropriate for the thirteen fields.
    Avoid extra filename, sequence or summary columns in the transaction sheet.
    """
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="24476B")
        cell.alignment = Alignment(vertical="center")
        sheet.column_dimensions[cell.column_letter].width = 22
    sheet.column_dimensions["F"].width = 70


def save_combined_eft_workbook(path, records, workbook_id):
    """Publish one Excel worksheet containing both eligible businesses.

    Create exactly the thirteen agreed headers on a sheet named EFT.
    Write selected transactions in source order, including duplicate rows.
    Save to a temporary sibling before publishing the completed workbook.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "EFT"
    sheet.append(OUTPUT_COLUMNS)
    for record in records:
        append_transaction_row(sheet, record, workbook_id)
    format_output_sheet(sheet)
    temporary = path.with_suffix(".tmp.xlsx")
    workbook.save(temporary)
    temporary.replace(path)
