"""Write the extended Wynk workbook with repeated headers and explicit cell types."""

from openpyxl import Workbook

from .workbook import format_output_sheet, format_transaction_cell
from .wynk_schema import WYNK_COLUMN_DEFINITIONS, WYNK_NUMERIC_FIELDS


def append_extended_wynk_transaction(sheet, projected):
    """Write one projected transaction in the exact thirty-one-column order.

    Keep repeated GL Code, Bank Name, Circle and LOB headers distinct by position.
    Write financial values numerically and identifiers as literal Excel text.
    Do not append Remarks or an unnamed provenance column.
    """
    sheet.append([projected[key] for key, _ in WYNK_COLUMN_DEFINITIONS])
    for cell, (key, _) in zip(sheet[sheet.max_row], WYNK_COLUMN_DEFINITIONS, strict=True):
        format_transaction_cell(cell, "Debit Amount" if key in WYNK_NUMERIC_FIELDS else "Text")


def save_extended_wynk_workbook(path, projections):
    """Publish the extended output using a code-defined worksheet contract.

    Build one Dummy Data sheet without copying any reference workbook.
    Preserve source ordering and format long descriptions for readability.
    Save a temporary sibling before publishing the completed Excel file.
    """
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Dummy Data"
    sheet.append([name for _, name in WYNK_COLUMN_DEFINITIONS])
    for record in projections:
        append_extended_wynk_transaction(sheet, record)
    format_output_sheet(sheet)
    sheet.column_dimensions["F"].width = 22
    sheet.column_dimensions["J"].width = sheet.column_dimensions["U"].width = 70
    temporary = path.with_suffix(".tmp.xlsx")
    workbook.save(temporary)
    temporary.replace(path)
