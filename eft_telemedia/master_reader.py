"""Read real mapping worksheets without using client expected-output data."""

import hashlib
from contextlib import closing
from dataclasses import dataclass
from io import BytesIO

from openpyxl import load_workbook

from .wynk_schema import ACCOUNT_COLUMNS, CHILD_MASTER_COLUMNS, MODE_COLUMNS


@dataclass(frozen=True)
class WynkMasterTables:
    """Hold the mapping snapshot and its checksum for one processing run."""

    child_rows: tuple
    mode_rows: tuple
    account_rows: tuple
    checksum: str


def render_master_cell_as_text(value):
    """Convert typed master values without parser-added numeric suffixes.

    Preserve text account numbers and their leading zeros exactly.
    Render whole-number numeric cells without an artificial decimal point.
    Leave blank cells empty rather than creating the string None.
    """
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(int(value)) if value == int(value) else str(value)
    return str(value).strip()


def locate_required_master_columns(header, required, sheet_name):
    """Resolve required worksheet columns by their normalized header names.

    Ignore outer spaces and header case while retaining original values.
    Reject absent or duplicated required headers before using any lookup.
    Return source positions without depending on worksheet column letters.
    """
    labels = [str(value or "").strip().casefold() for value in header]
    for name in required:
        if labels.count(name.casefold()) != 1:
            raise ValueError(f"{sheet_name} needs one {name!r} column")
    return {name: labels.index(name.casefold()) for name in required}


def read_mapping_worksheet_rows(workbook, sheet_name, columns):
    """Read one mapping table from its actual runtime worksheet.

    Validate headers and retain worksheet row numbers for review messages.
    Skip only rows with a blank key in this particular horizontal table.
    Never read the workbook's Bank Credit or example-output worksheets.
    """
    if sheet_name not in workbook.sheetnames:
        raise ValueError(f"Missing mapping worksheet: {sheet_name}")
    rows = workbook[sheet_name].iter_rows(values_only=True)
    positions = locate_required_master_columns(next(rows, ()), columns, sheet_name)
    records = []
    for number, values in enumerate(rows, 2):
        record = {
            name: render_master_cell_as_text(values[index]) for name, index in positions.items()
        }
        if record[columns[0]]:
            records.append(record | {"_master_row": number})
    return tuple(records)


def read_wynk_master_tables(path):
    """Load the three mapping tables from one immutable workbook snapshot.

    Read Child Master plus the two horizontal tables on Mode&GL.
    Use actual worksheet data rather than cached example formulas.
    Record a checksum and close the workbook before transaction processing.
    """
    content = path.read_bytes()
    with closing(load_workbook(BytesIO(content), read_only=True, data_only=True)) as workbook:
        children = read_mapping_worksheet_rows(workbook, "Child Master", CHILD_MASTER_COLUMNS)
        modes = read_mapping_worksheet_rows(workbook, "Mode&GL", MODE_COLUMNS)
        accounts = read_mapping_worksheet_rows(workbook, "Mode&GL", ACCOUNT_COLUMNS)
    return WynkMasterTables(children, modes, accounts, hashlib.sha256(content).hexdigest())
