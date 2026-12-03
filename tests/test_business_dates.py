"""Verify the daily processing clock, explicit overrides and source date interpretation."""

import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from eft_telemedia.business_dates import (
    parse_consolidated_transaction_date,
    previous_india_business_date,
)
from eft_telemedia.cli import parse_arguments


class BusinessDateTests(unittest.TestCase):
    def test_india_midnight_changes_the_previous_business_day(self):
        """Select yesterday relative to India rather than the host's timezone.

        Exercise instants on both sides of the India midnight boundary.
        Require the later instant to advance the business date by one day.
        Keep file receipt timestamps outside this calendar calculation.
        """
        before = datetime(2026, 11, 24, 18, 0, tzinfo=timezone.utc)
        after = datetime(2026, 11, 24, 19, 0, tzinfo=timezone.utc)
        self.assertEqual(previous_india_business_date(before), date(2026, 11, 23))
        self.assertEqual(previous_india_business_date(after), date(2026, 11, 24))

    def test_month_year_and_leap_day_boundaries(self):
        """Apply calendar-day subtraction across month and year boundaries.

        Include a leap-year case to avoid assuming fixed month lengths.
        Supply aware clock instants so host local settings are irrelevant.
        Verify the exact business date expected by daily output naming.
        """
        cases = [
            (datetime(2027, 1, 1, 12, tzinfo=timezone.utc), date(2026, 12, 31)),
            (datetime(2028, 3, 1, 12, tzinfo=timezone.utc), date(2028, 2, 29)),
        ]
        for instant, expected in cases:
            with self.subTest(instant=instant):
                self.assertEqual(previous_india_business_date(instant), expected)

    def test_cli_defaults_to_yesterday_and_allows_historical_override(self):
        """Use the daily clock default unless a business date is explicitly supplied.

        Mock only the external processing clock rather than selection rules.
        Keep input paths explicit for the standalone component.
        Confirm historical testing can select a date independently of today.
        """
        args = ["--input", "bank.csv", "--outputs-dir", "outputs"]
        with patch(
            "eft_telemedia.cli.previous_india_business_date", return_value=date(2026, 11, 24)
        ):
            self.assertEqual(parse_arguments(args).business_date, date(2026, 11, 24))
            self.assertEqual(
                parse_arguments(args + ["--business-date", "2026-11-18"]).business_date,
                date(2026, 11, 18),
            )

    def test_date_parser_rejects_blank_or_impossible_dates(self):
        """Require a usable source date instead of guessing another date field.

        Reject blank, impossible and malformed eligible transaction dates.
        Accept the established BRS format and unambiguous ISO format.
        Compare calendar values while retaining original strings in the exporter.
        """
        for value in ("", "31-Nov-2026", "not-a-date"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_consolidated_transaction_date(value)
        self.assertEqual(parse_consolidated_transaction_date("24-Nov-2026"), date(2026, 11, 24))
        self.assertEqual(parse_consolidated_transaction_date("2026-11-24"), date(2026, 11, 24))
