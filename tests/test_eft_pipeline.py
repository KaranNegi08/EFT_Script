"""Verify standalone EFT selection, preservation, publication and failure reporting."""

import csv
import json
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from eft_telemedia.pipeline import run_standalone_eft_pipeline
from eft_telemedia.schema import COLUMN_SOURCES, OUTPUT_COLUMNS, REQUIRED_COLUMNS
from eft_telemedia.source_reader import select_inr_mobility_and_telemedia
from eft_telemedia.workbook import generate_provisional_workbook_id, parse_export_amount


def source_transaction(**changes):
    """Build an eligible test transaction with meaningful identifier edge cases.

    Include leading zeros and narration beginning with an equals sign.
    Supply a four-place amount and a deliberately blank opposite amount.
    Allow individual tests to change only the relevant business condition.
    """
    row = dict.fromkeys(REQUIRED_COLUMNS, "")
    row.update(
        {
            "Bank Name": "Test Bank",
            "Sub Circle Name": "Mobility",
            "Mode": "EFT",
            "Currency": "INR",
            "Account Number": "000012345",
            "Reference No": "0000042",
            "UniCodeIdentifier": "000000123456",
            "Tran Date": "18-Nov-2026",
            "Segregation Date": "19-Nov-2026",
            "Particulars": "=literal narration",
            "Debit Amount": "",
            "Credit Amount": "123.1250",
        }
    )
    return row | changes


class EftPipelineTests(unittest.TestCase):
    def setUp(self):
        """Create an isolated source and output root for each test.

        Keep fixture files outside active project inputs and run histories.
        Register automatic cleanup even when a verification fails.
        Use a fixed business date to make filename assertions deterministic.
        """
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source.csv"
        self.outputs = self.root / "outputs"
        self.business_date = date(2026, 11, 18)

    def write_source(self, rows, fields=None):
        """Write only the source fixture required by the current test.

        Use the production input column names and UTF-8 CSV encoding.
        Preserve all supplied strings without Excel-style inference.
        Permit explicit malformed headers for validation test cases.
        """
        with self.source.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields or sorted(REQUIRED_COLUMNS))
            writer.writeheader()
            writer.writerows(rows)

    def run_pipeline(self):
        """Execute the real standalone pipeline against the current fixture.

        Exercise the production reader, selector and Excel exporter together.
        Keep the source and destination explicit rather than discovering files.
        Return the persisted result for assertions on counts and artifacts.
        """
        return run_standalone_eft_pipeline(self.source, self.business_date, self.outputs)

    def test_both_businesses_and_both_amount_sides_are_retained(self):
        """Include debit and credit rows across both agreed businesses.

        Exclude an unrelated business, foreign currency and a different mode.
        Accept label case and outer-space differences for selection.
        Verify selection does not silently impose a credit-only rule.
        """
        rows = [
            source_transaction(),
            source_transaction(
                **{"Sub Circle Name": " teleMEDIA ", "Debit Amount": "50", "Credit Amount": "0"}
            ),
            source_transaction(**{"Sub Circle Name": "AES"}),
            source_transaction(Currency="USD"),
            source_transaction(Mode="EFT-AES"),
        ]
        self.assertEqual(select_inr_mobility_and_telemedia(rows, self.business_date), rows[:2])

    def test_confirmed_abbreviations_are_selected_and_exported(self):
        """Map approved BRS abbreviations to the client Business labels.

        Accept MO and B&T while ignoring case and outer spaces.
        Preserve both eligible transactions through the complete export.
        Verify canonical Business values in the saved Excel cells.
        """
        rows = [source_transaction(**{"Sub Circle Name": value}) for value in (" mo ", " B&t ")]
        self.write_source(rows)
        result = self.run_pipeline()
        self.assertEqual(result["selected_rows"], 2)
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(
                [workbook.active[f"B{i}"].value for i in (2, 3)], ["Mobility", "Telemedia"]
            )

    def test_mob_and_bnt_are_not_assumed_to_be_approved_aliases(self):
        """Keep unapproved abbreviations outside the selected business subset.

        Model the distinct MOB label and the unsupported BNT spelling.
        Prevent partial label matching from adding unrelated accounts.
        Require an explicit later decision before accepting either label.
        """
        rows = [source_transaction(**{"Sub Circle Name": value}) for value in ("MOB", "BNT")]
        self.assertEqual(select_inr_mobility_and_telemedia(rows, self.business_date), [])

    def test_mixed_dates_export_only_the_requested_transaction_day(self):
        """Restrict an otherwise eligible mixed-date input to one business day.

        Include older and newer records in the same consolidated source.
        Keep source Segregation Date independent of transaction eligibility.
        Verify the actual workbook and manifest record the daily selection.
        """
        self.write_source(
            [
                source_transaction(**{"Tran Date": day})
                for day in ("17-Nov-2026", "18-Nov-2026", "19-Nov-2026")
            ]
        )
        result = self.run_pipeline()
        self.assertEqual((result["selected_rows"], result["excluded_other_business_dates"]), (1, 2))
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(workbook.active["E2"].value, "18-Nov-2026")
            self.assertEqual(workbook.active["M2"].value, "19-Nov-2026")
            self.assertEqual(workbook.active.max_row, 2)

    def test_invalid_eligible_date_records_failure_without_fallback(self):
        """Fail visibly when an otherwise eligible source date is unusable.

        Supply a valid Segregation Date to prevent an accidental fallback.
        Require the source Tran Date validation failure in the run manifest.
        Confirm no final workbook is produced for the invalid eligible batch.
        """
        self.write_source([source_transaction(**{"Tran Date": "not-a-date"})])
        with self.assertRaisesRegex(ValueError, "Invalid EFT source Tran Date"):
            self.run_pipeline()
        manifest = json.loads(next(self.outputs.glob("*/run_manifest.json")).read_text())
        self.assertEqual(manifest["status"], "failed")
        self.assertFalse(list(self.outputs.glob("*/MO*.xlsx")))

    def test_other_business_invalid_date_does_not_block_valid_eft(self):
        """Apply date validation only after currency, mode and business selection.

        Include an unrelated account with an invalid transaction date.
        Keep the valid eligible EFT transaction in the generated workbook.
        Avoid letting irrelevant source rows stop the selected daily export.
        """
        self.write_source(
            [
                source_transaction(),
                source_transaction(**{"Sub Circle Name": "AES", "Tran Date": "not-a-date"}),
            ]
        )
        self.assertEqual(self.run_pipeline()["selected_rows"], 1)

    def test_workbook_has_only_the_agreed_thirteen_columns(self):
        """Check the actual saved Excel contract rather than the mapping alone.

        Require one EFT sheet and exactly the agreed header ordering.
        Verify that duplicate source transactions remain separate output rows.
        Preserve the original source CSV bytes through the complete run.
        """
        self.write_source([source_transaction()] * 2)
        original = self.source.read_bytes()
        result = self.run_pipeline()
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(workbook.sheetnames, ["EFT"])
            self.assertEqual(tuple(c.value for c in workbook.active[1]), OUTPUT_COLUMNS)
            self.assertEqual((workbook.active.max_column, workbook.active.max_row), (13, 3))
        self.assertEqual(self.source.read_bytes(), original)

    def test_identifier_strings_and_literal_narration_survive_excel(self):
        """Verify leading zeros and text interpretation in the saved workbook.

        Ensure a narration starting with equals is not an Excel formula.
        Confirm all records reuse the same provisional six-digit workbook Id.
        Preserve transaction and segregation dates as supplied source text.
        """
        self.write_source([source_transaction()] * 2)
        result = self.run_pipeline()
        with closing(load_workbook(result["output_file"])) as workbook:
            sheet = workbook.active
            for column, source in COLUMN_SOURCES.items():
                if column not in {"Id", "Debit Amount", "Credit Amount"}:
                    self.assertEqual(
                        sheet.cell(2, OUTPUT_COLUMNS.index(column) + 1).value,
                        source_transaction()[source] or None,
                    )
            self.assertEqual(sheet["F2"].data_type, "s")
            self.assertEqual(sheet["C2"].value, sheet["C3"].value)
            self.assertRegex(sheet["C2"].value, r"^[1-9][0-9]{5}$")

    def test_numeric_amount_precision_and_blank_are_preserved(self):
        """Inspect numeric amounts after reopening the generated workbook.

        Preserve source blanks instead of converting them into zeros.
        Retain the four-place amount number format without scientific notation.
        Check source amount meaning independently of the writer implementation.
        """
        self.write_source([source_transaction()])
        with closing(load_workbook(self.run_pipeline()["output_file"])) as workbook:
            self.assertIsNone(workbook.active["H2"].value)
            self.assertEqual(workbook.active["I2"].value, 123.125)
            self.assertEqual(workbook.active["I2"].number_format, "0.0000")

    def test_failed_amount_export_is_recorded_without_final_workbook(self):
        """Require a failed manifest when selected source amounts are invalid.

        Exercise validation through the full pipeline, not a mocked exporter.
        Ensure a failed run does not publish a partial final workbook.
        Keep the original error available to operators in the run manifest.
        """
        self.write_source([source_transaction(**{"Credit Amount": "not-an-amount"})])
        with self.assertRaisesRegex(ValueError, "Invalid selected"):
            self.run_pipeline()
        manifest = json.loads(next(self.outputs.glob("*/run_manifest.json")).read_text())
        self.assertEqual(manifest["status"], "failed")
        self.assertFalse(list(self.outputs.glob("*/MO*.xlsx")))

    def test_repeated_runs_preserve_previous_workbooks(self):
        """Run the same source twice without replacing any earlier result.

        Require separate run directories for repeated business dates.
        Verify the first workbook remains byte-identical after the second run.
        Do not require random Id values to differ because collisions are possible.
        """
        self.write_source([source_transaction()])
        first = self.run_pipeline()
        original = Path(first["output_file"]).read_bytes()
        second = self.run_pipeline()
        self.assertNotEqual(first["output_file"], second["output_file"])
        self.assertEqual(Path(first["output_file"]).read_bytes(), original)

    def test_empty_selection_produces_header_only_and_zero_counts(self):
        """Report an empty eligible subset explicitly without inventing records.

        Exclude a foreign row even when its business and mode otherwise match.
        Produce the agreed headers so the empty output remains interpretable.
        Record selected and excluded counts alongside the saved workbook.
        """
        self.write_source([source_transaction(Currency="USD")])
        result = self.run_pipeline()
        self.assertEqual((result["selected_rows"], result["excluded_rows"]), (0, 1))
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(workbook.active.max_row, 1)

    def test_missing_required_column_is_recorded(self):
        """Reject input that cannot supply the agreed output contract.

        Model a malformed consolidated CSV containing an incomplete header.
        Confirm the run retains its failure state for subsequent investigation.
        Avoid manufacturing empty account or amount fields as a repair.
        """
        self.write_source([], fields=["Currency"])
        with self.assertRaisesRegex(ValueError, "Missing consolidated columns"):
            self.run_pipeline()
        manifest = json.loads(next(self.outputs.glob("*/run_manifest.json")).read_text())
        self.assertEqual(manifest["status"], "failed")

    def test_nonfinite_amounts_are_rejected(self):
        """Reject nonfinite values independently of their string spelling.

        Cover positive and negative infinity as well as NaN.
        Protect downstream numeric workbook cells from invalid financial data.
        Confirm the provisional generator always returns six numeric characters.
        """
        for value in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_export_amount(value)
        self.assertRegex(generate_provisional_workbook_id(), r"^[1-9][0-9]{5}$")


if __name__ == "__main__":
    unittest.main()
