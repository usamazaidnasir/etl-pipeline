"""
Unit Tests - CSV Transformer
=============================
Tests all transformation functions individually plus the full transformer.
Covers: date parsing, boolean normalization, numeric parsing,
        epoch conversion, PII masking, null handling.
"""
import pytest
import pandas as pd
from datetime import datetime
from etl.transformers.csv_transformer import (
    parse_date, parse_boolean, parse_numeric,
    epoch_to_timestamp, CSVTransformer,
)
from etl.utils.pii_masker import mask_value


# ── parse_date ────────────────────────────────────────────────────────────────
class TestParseDate:

    def test_weekday_month_ordinal(self):
        assert parse_date("Monday, June 30th, 2013") == datetime(2013, 6, 30)

    def test_month_ordinal_only(self):
        assert parse_date("September 30th, 2013") == datetime(2013, 9, 30)

    def test_iso_with_junk_suffix(self):
        assert parse_date("1986-06-23TEST") == datetime(1986, 6, 23)

    def test_us_format_with_time(self):
        assert parse_date("5/9/2006 13:29") == datetime(2006, 5, 9, 13, 29)

    def test_us_format_no_time(self):
        assert parse_date("3/8/1985 3:01") == datetime(1985, 3, 8, 3, 1)

    def test_iso_format(self):
        assert parse_date("1990-03-02") == datetime(1990, 3, 2)

    def test_not_a_date_returns_none(self):
        assert parse_date("not a date") is None

    def test_empty_string_returns_none(self):
        assert parse_date("") is None

    def test_none_returns_none(self):
        assert parse_date(None) is None


# ── parse_boolean ─────────────────────────────────────────────────────────────
class TestParseBoolean:

    def test_true_uppercase(self):
        assert parse_boolean("TRUE") is True

    def test_false_uppercase(self):
        assert parse_boolean("FALSE") is False

    def test_truee_typo(self):
        assert parse_boolean("truee") is True

    def test_false_underscore(self):
        assert parse_boolean("fal_se") is False

    def test_lowercase_true(self):
        assert parse_boolean("true") is True

    def test_lowercase_false(self):
        assert parse_boolean("false") is False

    def test_empty_returns_none(self):
        assert parse_boolean("") is None

    def test_none_returns_none(self):
        assert parse_boolean(None) is None

    def test_gibberish_returns_none(self):
        assert parse_boolean("xyz123") is None


# ── parse_numeric ─────────────────────────────────────────────────────────────
class TestParseNumeric:

    def test_rounds_to_2dp(self):
        assert parse_numeric("5004.671532") == 5004.67

    def test_integer_value(self):
        assert parse_numeric("3178") == 3178.00

    def test_null_string(self):
        assert parse_numeric("null") is None

    def test_none_string(self):
        assert parse_numeric("None") is None

    def test_empty_string(self):
        assert parse_numeric("") is None

    def test_none_input(self):
        assert parse_numeric(None) is None

    def test_high_precision(self):
        assert parse_numeric("674.5441267") == 674.54

    def test_exact_2dp(self):
        assert parse_numeric("290.67") == 290.67


# ── epoch_to_timestamp ────────────────────────────────────────────────────────
class TestEpochToTimestamp:

    def test_zero_epoch(self):
        result = epoch_to_timestamp("0")
        assert isinstance(result, datetime)
        assert result.year == 1970

    def test_valid_epoch(self):
        result = epoch_to_timestamp("1202190735")
        assert isinstance(result, datetime)

    def test_none_returns_none(self):
        assert epoch_to_timestamp(None) is None

    def test_invalid_string_returns_none(self):
        assert epoch_to_timestamp("not_a_number") is None

    def test_empty_string_returns_none(self):
        assert epoch_to_timestamp("") is None


# ── PII Masking ───────────────────────────────────────────────────────────────
class TestPIIMasking:

    def test_returns_64_char_hex(self):
        result = mask_value("Jennifer Green")
        assert result is not None
        assert len(result) == 64
        assert all(c in "0123456789abcdef" for c in result)

    def test_deterministic(self):
        assert mask_value("test") == mask_value("test")

    def test_different_inputs_differ(self):
        assert mask_value("Alice") != mask_value("Bob")

    def test_none_returns_none(self):
        assert mask_value(None) is None

    def test_empty_returns_none(self):
        assert mask_value("") is None

    def test_null_string_returns_none(self):
        assert mask_value("null") is None


# ── CSVTransformer (Integration) ──────────────────────────────────────────────
class TestCSVTransformer:

    def setup_method(self):
        self.transformer = CSVTransformer()

    def _sample(self):
        return pd.DataFrame([
            {
                "id": "6311", "name": "Jennifer Green",
                "address": "123 Main St", "color": "lime",
                "created_at": "Monday, June 30th, 2013",
                "last_login": "1202190735",
                "is_claimed": "TRUE", "paid_amount": "5004.671532",
            },
            {
                "id": "9031", "name": "Calvin Cook",
                "address": "Null", "color": "silver",
                "created_at": "1986-06-23TEST",
                "last_login": "623477862",
                "is_claimed": "truee", "paid_amount": "null",
            },
            {
                "id": "1889", "name": "Ryan Sanchez",
                "address": "352 Simmons Circle", "color": "white",
                "created_at": "not a date",
                "last_login": "1293151276",
                "is_claimed": "fal_se", "paid_amount": "None",
            },
        ])

    def test_returns_test_table(self):
        result = self.transformer.transform(self._sample())
        assert "test" in result

    def test_correct_row_count(self):
        result = self.transformer.transform(self._sample())
        assert len(result["test"]) == 3

    def test_ids_are_unique(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert df["id"].nunique() == len(df)

    def test_name_is_masked(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert df["name"].iloc[0] != "Jennifer Green"
        assert len(df["name"].iloc[0]) == 64

    def test_null_address_normalized(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert pd.isna(df["address"].iloc[1])

    def test_paid_amount_2dp(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert df["paid_amount"].iloc[0] == 5004.67

    def test_null_paid_amount(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert pd.isna(df["paid_amount"].iloc[1])

    def test_created_at_is_datetime(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert "datetime" in str(df["created_at"].dtype)

    def test_invalid_date_is_null(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert pd.isna(df["created_at"].iloc[2])

    def test_is_claimed_true(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert df["is_claimed"].iloc[0] is True

    def test_is_claimed_false(self):
        result = self.transformer.transform(self._sample())
        df = result["test"]
        assert df["is_claimed"].iloc[2] is False
