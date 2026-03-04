```python
"""
Unit Tests - CSV Transformer
=============================
Tests all transformation functions individually plus the full transformer.
Covers: date parsing, boolean normalization, numeric parsing,
        epoch conversion, PII masking, null handling.
"""
import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
import pandas as pd
from datetime import datetime
from etl.transformers.csv_transformer import (
    parse_dates_vectorized,
    parse_booleans,
    parse_numeric,
    epochs_to_timestamps,
    CSVTransformer,
)
from etl.utils.pii_masker import mask_value


# ── parse_dates_vectorized ────────────────────────────────────────────────────
class TestParseDates:

    def _parse(self, value):
        result = parse_dates_vectorized(pd.Series([value]))
        r = result.iloc[0]
        return None if pd.isna(r) else r.to_pydatetime().replace(tzinfo=None)

    def test_weekday_month_ordinal(self):
        assert self._parse("Monday, June 30th, 2013") == datetime(2013, 6, 30)

    def test_month_ordinal_only(self):
        assert self._parse("September 30th, 2013") == datetime(2013, 9, 30)

    def test_iso_with_junk_suffix(self):
        assert self._parse("1986-06-23TEST") == datetime(1986, 6, 23)

    def test_us_format_with_time(self):
        assert self._parse("5/9/2006 13:29") == datetime(2006, 5, 9, 13, 29)

    def test_us_format_with_seconds(self):
        assert self._parse("3/8/1985 3:01") == datetime(1985, 3, 8, 3, 1)

    def test_iso_with_seconds(self):
        assert self._parse("2006-05-09 13:29:58") == datetime(2006, 5, 9, 13, 29, 58)

    def test_iso_T_separator(self):
        assert self._parse("1990-12-24T18:37:12") == datetime(1990, 12, 24, 18, 37, 12)

    def test_iso_format_date_only(self):
        assert self._parse("1990-03-02") == datetime(1990, 3, 2)

    def test_not_a_date_returns_none(self):
        assert self._parse("not a date") is None

    def test_invalid_year_returns_none(self):
        assert self._parse("20001-01-01") is None

    def test_empty_string_returns_none(self):
        assert self._parse("") is None

    def test_none_returns_none(self):
        assert self._parse(None) is None


# ── parse_booleans ─────────────────────────────────────────────────────────────
class TestParseBooleans:

    def _parse(self, value):
        return parse_booleans(pd.Series([value])).iloc[0]

    def test_true_uppercase(self):
        assert self._parse("TRUE") is True

    def test_false_uppercase(self):
        assert self._parse("FALSE") is False

    def test_true_typo(self):
        assert self._parse("truee") is True

    def test_false_typo(self):
        assert self._parse("fal_se") is False

    def test_empty_returns_none(self):
        assert self._parse("") is None

    def test_none_returns_none(self):
        assert self._parse(None) is None

    def test_true_mixed_case(self):
        assert self._parse("True") is True

    def test_false_mixed_case(self):
        assert self._parse("False") is False


# ── parse_numeric ─────────────────────────────────────────────────────────────
class TestParseNumeric:

    def _parse(self, value):
        result = parse_numeric(pd.Series([value])).iloc[0]
        return None if pd.isna(result) else result

    def test_valid_float(self):
        assert self._parse("5004.671532") == 5004.67

    def test_valid_integer(self):
        assert self._parse("100") == 100.0

    def test_null_string(self):
        assert self._parse("null") is None

    def test_none_string(self):
        assert self._parse("None") is None

    def test_empty_string(self):
        assert self._parse("") is None

    def test_rounding_2dp(self):
        assert self._parse("1.999") == 2.0

    def test_nan_string(self):
        assert self._parse("nan") is None


# ── epochs_to_timestamps ──────────────────────────────────────────────────────
class TestEpochToTimestamp:

    def _parse(self, value):
        result = epochs_to_timestamps(pd.Series([str(value)])).iloc[0]
        return None if pd.isna(result) else result.to_pydatetime().replace(tzinfo=None)

    def test_known_epoch(self):
        # Verified: 1202190735 -> 2008-02-05 05:52:15
        assert self._parse(1202190735) == datetime(2008, 2, 5, 5, 52, 15)

    def test_zero_epoch(self):
        assert self._parse(0) == datetime(1970, 1, 1, 0, 0, 0)

    def test_invalid_returns_none(self):
        result = epochs_to_timestamps(pd.Series(["not_a_number"])).iloc[0]
        assert pd.isna(result)


# ── CSVTransformer (full pipeline) ────────────────────────────────────────────
class TestCSVTransformer:

    def _make_row(self, **kwargs):
        defaults = {
            'id': '1', 'name': 'John Doe', 'address': '123 Main St',
            'color': 'blue', 'created_at': 'Monday, June 30th, 2013',
            'last_login': '1202190735', 'is_claimed': 'TRUE', 'paid_amount': '9.99'
        }
        defaults.update(kwargs)
        return pd.DataFrame([defaults])

    def test_full_transform_returns_test_table(self):
        result = CSVTransformer().transform(self._make_row())
        assert 'test' in result

    def test_id_is_integer(self):
        result = CSVTransformer().transform(self._make_row(id='42'))['test']
        assert result['id'].iloc[0] == 42

    def test_created_at_is_timestamp(self):
        result = CSVTransformer().transform(self._make_row())['test']
        assert pd.notna(result['created_at'].iloc[0])

    def test_last_login_epoch_parsed(self):
        result = CSVTransformer().transform(self._make_row(last_login='1202190735'))['test']
        assert result['last_login'].iloc[0] == pd.Timestamp('2008-02-05 05:52:15')

    def test_is_claimed_true(self):
        result = CSVTransformer().transform(self._make_row(is_claimed='TRUE'))['test']
        assert result['is_claimed'].iloc[0] is True

    def test_is_claimed_false(self):
        result = CSVTransformer().transform(self._make_row(is_claimed='FALSE'))['test']
        assert result['is_claimed'].iloc[0] is False

    def test_is_claimed_typo_true(self):
        result = CSVTransformer().transform(self._make_row(is_claimed='truee'))['test']
        assert result['is_claimed'].iloc[0] is True

    def test_is_claimed_typo_false(self):
        result = CSVTransformer().transform(self._make_row(is_claimed='fal_se'))['test']
        assert result['is_claimed'].iloc[0] is False

    def test_paid_amount_rounded(self):
        result = CSVTransformer().transform(self._make_row(paid_amount='9.999'))['test']
        assert result['paid_amount'].iloc[0] == 10.0

    def test_paid_amount_null(self):
        result = CSVTransformer().transform(self._make_row(paid_amount='null'))['test']
        assert pd.isna(result['paid_amount'].iloc[0])

    def test_name_pii_masked(self):
        result = CSVTransformer().transform(self._make_row(name='John Doe'))['test']
        assert len(result['name'].iloc[0]) == 64  # SHA-256

    def test_address_pii_masked(self):
        result = CSVTransformer().transform(self._make_row(address='123 Main St'))['test']
        assert len(result['address'].iloc[0]) == 64  # SHA-256

    def test_null_id_row_dropped(self):
        result = CSVTransformer().transform(self._make_row(id='not_an_id'))['test']
        assert len(result) == 0

    def test_duplicate_id_dropped(self):
        df = pd.concat([self._make_row(id='1'), self._make_row(id='1')])
        result = CSVTransformer().transform(df)['test']
        assert len(result) == 1

    def test_iso_with_seconds_parsed(self):
        result = CSVTransformer().transform(self._make_row(created_at='2006-05-09 13:29:58'))['test']
        assert result['created_at'].iloc[0] == pd.Timestamp('2006-05-09 13:29:58')

    def test_iso_T_separator_parsed(self):
        result = CSVTransformer().transform(self._make_row(created_at='1990-12-24T18:37:12'))['test']
        assert result['created_at'].iloc[0] == pd.Timestamp('1990-12-24 18:37:12')

    def test_junk_suffix_parsed(self):
        result = CSVTransformer().transform(self._make_row(created_at='1986-06-23TEST'))['test']
        assert result['created_at'].iloc[0] == pd.Timestamp('1986-06-23')

    def test_genuinely_invalid_date_is_null(self):
        result = CSVTransformer().transform(self._make_row(created_at='not a date'))['test']
        assert pd.isna(result['created_at'].iloc[0])