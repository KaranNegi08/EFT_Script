"""Verify scoped Wynk selection, real worksheet lookups, formulas and review handling."""

import csv
import io
import json
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
from wynk_fixtures import build_wynk_source_record, write_wynk_runtime_master, write_wynk_source_csv

from eft_telemedia.cli import main, parse_arguments
from eft_telemedia.master_reader import read_wynk_master_tables
from eft_telemedia.wynk_lookups import lookup_child_account_by_gl_and_currency
from eft_telemedia.wynk_pipeline import run_standalone_wynk_pipeline
from eft_telemedia.wynk_schema import WYNK_COLUMN_DEFINITIONS


class WynkPipelineTests(unittest.TestCase):
    def setUp(self):
        """Prepare a temporary consolidated source and a real mapping workbook.

        Keep all source, output and master paths separate from project data.
        Include no client expected-output or example transaction worksheets.
        Register automatic cleanup for both passing and failing test cases.
        """
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source, self.master = self.root / "source.csv", self.root / "master.xlsx"
        self.outputs = self.root / "outputs"
        write_wynk_runtime_master(self.master)

    def run_wynk(self, records):
        """Execute the complete production branch against supplied source records.

        Read the master workbook from disk using the actual runtime loader.
        Exercise projection, review reporting and saved-workbook generation.
        Use a fixed date so transactions outside that day remain excluded.
        """
        write_wynk_source_csv(self.source, records)
        return run_standalone_wynk_pipeline(
            self.source, date(2026, 11, 24), self.outputs, self.master
        )

    def read_review_rows(self, result):
        """Read the generated review artifact independently of the pipeline.

        Preserve all source identifiers as strings for exact comparisons.
        Include reasons and logical input positions for exception assertions.
        Return each record without normalizing away failed source values.
        """
        with Path(result["review_file"]).open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_scoped_selection_uses_mode_subcircle_and_business_date(self):
        """Include only the agreed Wynk branch for the requested transaction day.

        Exclude plain EFT, non-Wynk EFT-AES and older transaction dates.
        Accept source label case and surrounding spaces.
        Retain the supported selected row without an account eligibility list.
        """
        rows = [
            build_wynk_source_record(Mode=" eft-aes ", **{"Sub Circle Name": " WYNK "}),
            build_wynk_source_record(Mode="EFT"),
            build_wynk_source_record(**{"Sub Circle Name": "AES"}),
            build_wynk_source_record(**{"Tran Date": "23-Nov-2026"}),
        ]
        result = self.run_wynk(rows)
        self.assertEqual(
            (result["input_rows"], result["selected_rows"], result["exported_rows"]), (4, 1, 1)
        )
        self.assertEqual(result["excluded_other_business_dates"], 1)

    def test_exact_thirty_one_column_contract_and_confirmed_source_lob(self):
        """Verify header positions including the four repeated column names.

        Exclude both Remarks and the unnamed provenance column.
        Require source LOB in column C rather than the Sub Circle Name.
        Keep source values separate from the independently mapped display fields.
        """
        result = self.run_wynk([build_wynk_source_record()])
        with closing(load_workbook(result["output_file"])) as workbook:
            sheet = workbook.active
            self.assertEqual(workbook.sheetnames, ["Dummy Data"])
            self.assertEqual(
                tuple(c.value for c in sheet[1]), tuple(name for _, name in WYNK_COLUMN_DEFINITIONS)
            )
            self.assertEqual(sheet.max_column, 31)
            self.assertEqual((sheet["A2"].value, sheet["C2"].value), ("Xtelify Ltd", "Xtelify Ltd"))
            self.assertEqual(
                (sheet["B2"].value, sheet["X2"].value), ("Original Bank", "Mapped-Wynk")
            )
            self.assertEqual(sheet["Z2"].value, "Mapped LOB")

    def test_child_lookup_disambiguates_the_same_gl_by_currency(self):
        """Resolve distinct child identifiers for one GL with two currencies.

        Exercise the lookup separately from deferred foreign amount handling.
        Match the Child Master worksheet's C. CODE value case-insensitively.
        Ensure a GL-only first-row lookup cannot pass this test.
        """
        tables = read_wynk_master_tables(self.master)
        self.assertEqual(
            lookup_child_account_by_gl_and_currency(build_wynk_source_record(), tables), "CHILD-INR"
        )
        self.assertEqual(
            lookup_child_account_by_gl_and_currency(
                build_wynk_source_record(Currency="usd"), tables
            ),
            "CHILD-USD",
        )

    def test_posting_gl_is_read_from_mode_table_not_hardcoded(self):
        """Change the actual runtime Mode&GL mapping and follow it to output.

        Keep the source bank GL unchanged in its separate output column.
        Require a different mapped posting GL to appear as text.
        Avoid using the client's sample posting GL as a code constant.
        """
        write_wynk_runtime_master(self.master, posting_gl=9876543)
        result = self.run_wynk([build_wynk_source_record()])
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(workbook.active["F2"].value, "2413404")
            self.assertEqual(workbook.active["W2"].value, "9876543")

    def test_full_description_cheque_suffix_and_text_identifiers(self):
        """Check the approved formulas against independently specified values.

        Retain full Bank_ref while deriving only its final fifteen characters.
        Keep account, BU and identifier leading zeros intact in Excel.
        Use the mapped bank label inside the generated full Wynk description.
        """
        result = self.run_wynk([build_wynk_source_record()])
        with closing(load_workbook(result["output_file"])) as workbook:
            sheet = workbook.active
            self.assertEqual(
                sheet["U2"].value,
                "EFT^000000123456^DATE:24-Nov-26^Original narration^00012345678901234567^Mapped-Wynk",
            )
            self.assertEqual(sheet["V2"].value, "345678901234567")
            self.assertEqual((sheet["G2"].value, sheet["E2"].value), ("000123456", "00837"))
            self.assertEqual(sheet["L2"].value, "00012345678901234567")
            self.assertEqual(sheet["S2"].value, "Xtelify Ltd0001234562413404INR")

    def test_debit_only_record_is_exported_with_the_debit_check_branch(self):
        """Keep debit transactions because no credit-only eligibility rule exists.

        Apply AMT equal to source credit plus debit using rate one.
        Compare collected amount against debit when credit is not positive.
        Preserve the original blank credit instead of writing a source zero.
        """
        result = self.run_wynk(
            [build_wynk_source_record(**{"Debit Amount": "42.1250", "Credit Amount": ""})]
        )
        with closing(load_workbook(result["output_file"])) as workbook:
            sheet = workbook.active
            self.assertEqual(
                (sheet["AA2"].value, sheet["AC2"].value, sheet["AD2"].value), (42.125, 42.125, 0)
            )
            self.assertEqual(sheet["AE2"].value, "Debit")
            self.assertIsNone(sheet["O2"].value)
            self.assertEqual(sheet["AA2"].number_format, "0.0000")

    def test_both_amount_sides_follow_the_confirmed_formula_without_extra_filter(self):
        """Apply the explicit IF formula when both source amount sides exist.

        Do not introduce a new amount-side eligibility rejection.
        Compare the calculated sum against positive source credit.
        Leave the nonzero check available for downstream evaluation.
        """
        result = self.run_wynk(
            [build_wynk_source_record(**{"Debit Amount": "10", "Credit Amount": "20"})]
        )
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual((workbook.active["AA2"].value, workbook.active["AD2"].value), (30, 10))
            self.assertEqual(workbook.active["AE2"].value, "Credit")

    def test_deferred_currencies_are_selected_then_reported_not_silently_lost(self):
        """Separate business eligibility from deferred amount-processing support.

        Include USD, other foreign currency and INR narration mentioning USD.
        Keep valid INR output while reporting each deferred original record.
        Reconcile all four selected records to export or review counts.
        """
        rows = [
            build_wynk_source_record(),
            build_wynk_source_record(Currency="USD"),
            build_wynk_source_record(Currency="EUR"),
            build_wynk_source_record(Particulars="INW USD100@90, Remitter"),
        ]
        result = self.run_wynk(rows)
        self.assertEqual(
            (result["selected_rows"], result["exported_rows"], result["review_rows"]), (4, 1, 3)
        )
        self.assertEqual(
            [r["input_record"] for r in self.read_review_rows(result)], ["2", "3", "4"]
        )

    def test_missing_child_mapping_reports_row_and_continues(self):
        """Hold only the affected record when a bank GL has no child mapping.

        Keep the correctly mapped transaction in the same invocation.
        Retain the missing GL and original reference in the review CSV.
        Require a clear lookup failure reason rather than an empty child Id.
        """
        result = self.run_wynk(
            [build_wynk_source_record(), build_wynk_source_record(**{"Bank GL Code": "999"})]
        )
        self.assertEqual((result["exported_rows"], result["review_rows"]), (1, 1))
        review = self.read_review_rows(result)[0]
        self.assertEqual(review["Bank GL Code"], "999")
        self.assertIn("Child Master", review["reason"])

    def test_ambiguous_child_mapping_is_not_resolved_by_first_row(self):
        """Report conflicting child rows for the same confirmed lookup key.

        Include two different identifiers under one GL and INR currency.
        Require a review record and a header-only final workbook.
        Prevent arbitrary first-row mapping from creating an accounting error.
        """
        write_wynk_runtime_master(
            self.master, children=[(2413404, "INR", "A"), (2413404, "INR", "B")]
        )
        result = self.run_wynk([build_wynk_source_record()])
        self.assertEqual((result["exported_rows"], result["review_rows"]), (0, 1))
        self.assertIn("found 2", self.read_review_rows(result)[0]["reason"])

    def test_missing_account_labels_are_reviewed_without_bank_name_fallback(self):
        """Require the actual account mapping for the extended display fields.

        Retain leading zeros rather than shortening the account string.
        Avoid substituting an original bank name for a missing mapped label.
        Keep the selected transaction visible in the review report.
        """
        result = self.run_wynk([build_wynk_source_record(**{"Account Number": "123456"})])
        self.assertEqual(result["review_rows"], 1)
        self.assertIn("Mode&GL account", self.read_review_rows(result)[0]["reason"])

    def test_missing_posting_mode_is_reviewed(self):
        """Use only the explicitly supplied EFT posting mode mapping.

        Remove EFT from the master while leaving other lookup data valid.
        Require review rather than reverting to the sample GL constant.
        Preserve the original selected record for client correction.
        """
        write_wynk_runtime_master(self.master, mode="CHQ")
        result = self.run_wynk([build_wynk_source_record()])
        self.assertIn("Mode&GL mode", self.read_review_rows(result)[0]["reason"])

    def test_malformed_amount_is_reviewed_while_valid_transaction_exports(self):
        """Reject malformed numeric data at the affected transaction boundary.

        Keep valid rows running instead of failing an entire mapped batch.
        Preserve the invalid amount string and its explanatory reason.
        Verify selected totals still balance to export and review counts.
        """
        result = self.run_wynk(
            [build_wynk_source_record(), build_wynk_source_record(**{"Credit Amount": "bad"})]
        )
        self.assertEqual(
            (result["selected_rows"], result["exported_rows"], result["review_rows"]), (2, 1, 1)
        )
        self.assertEqual(self.read_review_rows(result)[0]["Credit Amount"], "bad")

    def test_duplicate_source_occurrences_and_literal_narration_are_preserved(self):
        """Preserve repeated transactions without applying an unapproved duplicate rule.

        Include narration starting with equals to verify literal Excel storage.
        Keep both selected occurrences and their complete descriptions.
        Ensure input text cannot become an executable worksheet formula.
        """
        result = self.run_wynk([build_wynk_source_record(Particulars="=literal")] * 2)
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual(workbook.active.max_row, 3)
            self.assertEqual(workbook.active["J2"].value, "=literal")
            self.assertEqual(workbook.active["J2"].data_type, "s")

    def test_missing_master_setup_failure_is_recorded(self):
        """Record master initialization failures before a workbook can be published.

        Use a missing runtime master with an otherwise valid consolidated CSV.
        Require a failed manifest for the new invocation.
        Prevent failures during setup from appearing as an unprocessed success.
        """
        self.master.unlink()
        with self.assertRaises(FileNotFoundError):
            self.run_wynk([build_wynk_source_record()])
        manifest = json.loads(next(self.outputs.glob("*/run_manifest.json")).read_text())
        self.assertEqual(manifest["status"], "failed")

    def test_master_workbook_requires_only_actual_mapping_worksheets(self):
        """Prove that no Bank Credit, dummy output or reference sheets are needed.

        Inspect the fixture workbook independently of the runtime loader.
        Require successful generation using only the two mapping worksheets.
        Keep expected client output files entirely absent from the test folder.
        """
        with closing(load_workbook(self.master)) as workbook:
            self.assertEqual(workbook.sheetnames, ["Child Master", "Mode&GL"])
        self.assertEqual(self.run_wynk([build_wynk_source_record()])["exported_rows"], 1)

    def test_empty_date_selection_does_not_reuse_other_days_transactions(self):
        """Produce an explicit empty output when the selected day has no Wynk rows.

        Leave an older transaction in the consolidated source.
        Require zero selected, exported and reviewed transaction counts.
        Avoid borrowing records from another day just to populate the workbook.
        """
        result = self.run_wynk([build_wynk_source_record(**{"Tran Date": "23-Nov-2026"})])
        self.assertEqual(
            (result["selected_rows"], result["exported_rows"], result["review_rows"]), (0, 0, 0)
        )
        with closing(load_workbook(result["output_file"])) as workbook:
            self.assertEqual((workbook.active.max_row, workbook.active.max_column), (1, 31))

    def test_common_standalone_cli_dispatches_wynk(self):
        """Exercise the actual entry point options for the new standalone branch.

        Supply the runtime master explicitly and keep the business date fixed.
        Capture the formatted operator summary without suppressing failures.
        Require a successful command status and an exported transaction count.
        """
        write_wynk_source_csv(self.source, [build_wynk_source_record()])
        args = [
            "--component",
            "wynk",
            "--input",
            str(self.source),
            "--child-master",
            str(self.master),
            "--business-date",
            "2026-11-24",
            "--outputs-dir",
            str(self.outputs),
        ]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(args), 0)
        self.assertIn("EXPORTED | 1", output.getvalue())

    def test_cli_requires_master_only_for_wynk(self):
        """Validate component-specific input requirements before processing starts.

        Keep existing Mobility/Telemedia invocations backwards compatible.
        Require an explicit master path when selecting the new Wynk component.
        Report the missing option through the argument parser's normal failure.
        """
        args = ["--input", str(self.source), "--outputs-dir", str(self.outputs)]
        self.assertEqual(parse_arguments(args).component, "mobility-telemedia")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_arguments(args + ["--component", "wynk"])


if __name__ == "__main__":
    unittest.main()
