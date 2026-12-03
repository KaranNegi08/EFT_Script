"""Define the agreed output mapping without runtime example workbooks."""

COLUMN_SOURCES = {
    "Bank": "Bank Name",
    "Business": "Sub Circle Name",
    "Id": None,
    "AccountNumber": "Account Number",
    "TranDate": "Tran Date",
    "Particulars": "Particulars",
    "Reference No": "Reference No",
    "Debit Amount": "Debit Amount",
    "Credit Amount": "Credit Amount",
    "Mode": "Mode",
    "Circle": "Bank Circle Name",
    "UniCodeIdentifier": "UniCodeIdentifier",
    "Segregation Date": "Segregation Date",
}
OUTPUT_COLUMNS = tuple(COLUMN_SOURCES)
REQUIRED_COLUMNS = {source for source in COLUMN_SOURCES.values() if source} | {"Currency"}
BUSINESS_LABELS = {
    "mo": "Mobility",
    "b&t": "Telemedia",
    "mobility": "Mobility",
    "telemedia": "Telemedia",
}
AMOUNT_COLUMNS = {"Debit Amount", "Credit Amount"}
