"""Expose the independent EFT command before backend integration."""

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from .business_dates import previous_india_business_date
from .pipeline import run_standalone_eft_pipeline
from .wynk_pipeline import run_standalone_wynk_pipeline


def parse_arguments(arguments=None):
    """Read source, output root and an optional business-date override.

    Require callers to choose a consolidated CSV instead of guessing a run.
    Default to yesterday in India; accept ISO dates for historical testing.
    Keep path configuration outside the code through command-line options.
    """
    parser = create_component_argument_parser()
    options = parser.parse_args(arguments)
    if options.component == "wynk" and options.child_master is None:
        parser.error("--child-master is required for --component wynk")
    return options


def create_component_argument_parser():
    """Define the shared standalone entry point and component-specific inputs.

    Keep Mobility/Telemedia as the existing default for backwards compatibility.
    Require explicit source/output paths and allow historical business dates.
    Add the real master workbook path only for the extended Wynk branch.
    """
    parser = argparse.ArgumentParser(
        description="Create Mobility/Telemedia or extended Wynk EFT output"
    )
    add_shared_processing_arguments(parser)
    parser.add_argument(
        "--component", choices=("mobility-telemedia", "wynk"), default="mobility-telemedia"
    )
    parser.add_argument("--child-master", type=Path, help="Runtime Child Master mapping workbook")
    return parser


def add_shared_processing_arguments(parser):
    """Add input, output and daily-date options shared by both EFT branches.

    Require explicit runtime paths instead of reading reference directories.
    Default to the preceding India calendar day for normal daily operation.
    Allow the operator to override that date for historical verification.
    """
    parser.add_argument("--input", type=Path, required=True, help="BRS consolidated CSV")
    parser.add_argument(
        "--business-date",
        type=date.fromisoformat,
        default=previous_india_business_date(),
        help="Transaction date YYYY-MM-DD; default: yesterday in India",
    )
    parser.add_argument("--outputs-dir", type=Path, required=True)


def print_run_summary(manifest):
    """Display concise transaction statistics and the published output path.

    Show selected and excluded counts without listing private source rows.
    Identify that the workbook Id policy is temporary pending client advice.
    Direct operators to the final file after the successful export stage.
    """
    if manifest.get("component") == "wynk":
        return print_wynk_run_summary(manifest)
    print(f"READ     | {manifest['input_rows']} source transactions")
    print(f"SELECTED | {manifest['selected_rows']} INR Mobility/Telemedia EFT transactions")
    print(f"EXCLUDED | {manifest['excluded_rows']} transactions outside the filter")
    print(
        f"DATE     | {manifest['business_date']} | {manifest['excluded_other_business_dates']} eligible rows from other dates excluded"
    )
    print(f"BUSINESS | {manifest['source_business_counts']}")
    print(f"ID       | {manifest['provisional_workbook_id']} (provisional, shared per workbook)")
    print(f"OUTPUT   | {manifest['output_file']}")


def print_wynk_run_summary(manifest):
    """Display exported and reviewed counts for the extended Wynk branch.

    Distinguish selected business records from successful workbook rows.
    Identify the chosen transaction date and review report location.
    Avoid logging private narration or account-level transaction data.
    """
    print(f"READ     | {manifest['input_rows']} source transactions")
    print(f"DATE     | {manifest['business_date']} | source Tran Date")
    print(f"SELECTED | {manifest['selected_rows']} EFT-AES + Wynk transactions")
    print(f"EXPORTED | {manifest['exported_rows']} extended Wynk transactions")
    print(f"REVIEW   | {manifest['review_rows']} transactions | {manifest['review_file']}")
    print(f"OUTPUT   | {manifest['output_file']}")


def run_requested_component(options):
    """Dispatch the selected branch through the same standalone entry point.

    Keep financial selection and mapping inside the respective component modules.
    Pass all input locations explicitly without discovering expected outputs.
    Do not integrate either branch into the common backend worker yet.
    """
    if options.component == "wynk":
        return run_standalone_wynk_pipeline(
            options.input, options.business_date, options.outputs_dir, options.child_master
        )
    return run_standalone_eft_pipeline(options.input, options.business_date, options.outputs_dir)


def main(arguments=None):
    """Execute one standalone EFT run and return a command exit status.

    Keep this command independent of the existing combined worker.
    Surface validation and filesystem failures as concise error messages.
    Print successful transaction counts only after publishing the workbook.
    """
    options = parse_arguments(arguments)
    try:
        manifest = run_requested_component(options)
    except (OSError, ValueError, csv.Error) as error:
        print(f"FAILED   | {error}", file=sys.stderr)
        return 1
    print_run_summary(manifest)
    return 0
