"""Define the extended Wynk contract with explicit keys for repeated Excel headers."""

WYNK_COLUMN_DEFINITIONS = (
    ("entity", "Entity Name"),
    ("bank", "Bank Name"),
    ("lob", "LOB"),
    ("circle", "Circle"),
    ("bu", "BU"),
    ("bank_gl", "GL Code"),
    ("account", "Account Number"),
    ("currency", "Bank Currency"),
    ("date", "Date"),
    ("description", "Description"),
    ("customer_ref", "Customer Ref"),
    ("reference", "Bank_ref"),
    ("other_ref", "Other Ref"),
    ("debit", "Debit_Amt"),
    ("credit", "Credit_Amt"),
    ("mode", "Mode"),
    ("identifier", "UniCodeIdentifier"),
    ("segregation_date", "Segregation Date"),
    ("concatenation", "Concatinate"),
    ("child_id", "Child Account id"),
    ("particulars", "Particulars"),
    ("cheque", "chq no"),
    ("posting_gl", "GL Code"),
    ("mapped_bank", "Bank Name"),
    ("mapped_circle", "Circle"),
    ("mapped_lob", "LOB"),
    ("amount", "AMT"),
    ("rate", "Rate"),
    ("collected_inr", "Collected amount in INR"),
    ("check", "Check"),
    ("side", "Debit/Credit"),
)
WYNK_SOURCE_FIELDS = {
    "entity": "LOB",
    "bank": "Bank Name",
    "lob": "LOB",
    "circle": "Bank Circle Name",
    "bu": "Bank BU Code",
    "bank_gl": "Bank GL Code",
    "account": "Account Number",
    "currency": "Currency",
    "date": "Tran Date",
    "description": "Particulars",
    "reference": "Reference No",
    "identifier": "UniCodeIdentifier",
    "segregation_date": "Segregation Date",
}
WYNK_REQUIRED_COLUMNS = set(WYNK_SOURCE_FIELDS.values()) | {
    "Mode",
    "Sub Circle Name",
    "Debit Amount",
    "Credit Amount",
}
WYNK_NUMERIC_FIELDS = {"debit", "credit", "amount", "rate", "collected_inr", "check"}
CHILD_MASTER_COLUMNS = ("GL Code", "C. CODE", "FX External Account No")
MODE_COLUMNS = ("Mode", "GL")
ACCOUNT_COLUMNS = ("Account NO", "Bank Name", "Circle", "LOB")
