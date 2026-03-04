"""
Unit Tests - JSON Transformer
==============================
Tests timestamp parsing, date parsing, table flattening,
FK integrity, PII masking, and missing field handling.
"""
import pytest
import pandas as pd
from datetime import datetime, date
from etl.transformers.json_transformer import (
    parse_malformed_timestamp, parse_date_field, JSONTransformer,
)


# ── parse_malformed_timestamp ─────────────────────────────────────────────────
class TestParseMalformedTimestamp:

    def test_unix_epoch_integer(self):
        result = parse_malformed_timestamp(881885008)
        assert isinstance(result, datetime)

    def test_valid_iso(self):
        result = parse_malformed_timestamp("2020-01-15T10:30:00")
        assert result == datetime(2020, 1, 15, 10, 30, 0)

    def test_malformed_overflow_seconds(self):
        result = parse_malformed_timestamp("2003-09-19T13:43:1063950217")
        assert isinstance(result, datetime)
        assert result.year == 2003
        assert result.month == 9
        assert result.day == 19

    def test_none_returns_none(self):
        assert parse_malformed_timestamp(None) is None

    def test_zero_epoch(self):
        result = parse_malformed_timestamp(0)
        assert isinstance(result, datetime)
        assert result.year == 1970


# ── parse_date_field ──────────────────────────────────────────────────────────
class TestParseDateField:

    def test_valid_date(self):
        assert parse_date_field("1983-05-15") == date(1983, 5, 15)

    def test_invalid_returns_none(self):
        assert parse_date_field("not-a-date") is None

    def test_none_returns_none(self):
        assert parse_date_field(None) is None

    def test_empty_returns_none(self):
        assert parse_date_field("") is None


# ── JSONTransformer (Integration) ─────────────────────────────────────────────
class TestJSONTransformer:

    def setup_method(self):
        self.transformer = JSONTransformer()

    def _sample(self):
        return [
            {
                "user_id": "e9703a66-6556-4b48-8a0b-0ace129d7a11",
                "created_at": "2003-09-19T13:43:1063950217",
                "updated_at": "1986-01-02T09:49:505014546",
                "logged_at": 881885008,
                "user_details": {
                    "name": "Joshua Webster",
                    "dob": "1983-05-15",
                    "address": "208 Ewing Pine\nNorth Dana, MN 35292",
                    "username": "bboyle@garza-shelton.net",
                    "password": "M!*(W7SpoU",
                    "national_id": "199-43-8140",
                    "telephone_numbers": ["001-640-924-3637x268", "001-127-583-8338x85397"],
                },
                "jobs_history": [
                    {
                        "id": "8c48a084-27d7-4f13-98fe-10b802275103",
                        "occupation": "Set designer",
                        "is_fulltime": False,
                        "start": "1996-12-26",
                        "end": "1997-10-02",
                    }
                ],
            },
            {
                "user_id": "2bde2981-4bd8-4da0-ab3b-9ff26a4cebd8",
                "created_at": "1985-11-19T11:41:501219666",
                "updated_at": "2018-09-25T18:59:1537873163",
                "logged_at": 28996822,
                "user_details": {
                    "name": "Savannah Jones",
                    "telephone_numbers": ["(168)847-2979x521", "(975)922-1242x44183"],
                    "username": "brandi64@hotmail.com",
                    "password": "#5NuAlgmZT",
                    "national_id": "227-03-5464",
                },
                "jobs_history": [
                    {
                        "id": "51c8cffd-98be-4f0d-a85b-3793494fed9d",
                        "occupation": "Counselling psychologist",
                        "is_fulltime": False,
                        "start": "1989-12-24",
                    }
                ],
            },
        ]

    def test_returns_three_tables(self):
        result = self.transformer.transform(self._sample())
        assert "users" in result
        assert "telephone_numbers" in result
        assert "jobs_history" in result

    def test_users_count(self):
        result = self.transformer.transform(self._sample())
        assert len(result["users"]) == 2

    def test_phones_exploded(self):
        result = self.transformer.transform(self._sample())
        # 2 phones + 2 phones = 4
        assert len(result["telephone_numbers"]) == 4

    def test_jobs_exploded(self):
        result = self.transformer.transform(self._sample())
        assert len(result["jobs_history"]) == 2

    def test_name_masked(self):
        result = self.transformer.transform(self._sample())
        df = result["users"]
        assert df["name"].iloc[0] != "Joshua Webster"
        assert len(df["name"].iloc[0]) == 64

    def test_password_masked(self):
        result = self.transformer.transform(self._sample())
        df = result["users"]
        assert df["password"].iloc[0] != "M!*(W7SpoU"
        assert len(df["password"].iloc[0]) == 64

    def test_national_id_masked(self):
        result = self.transformer.transform(self._sample())
        df = result["users"]
        assert df["national_id"].iloc[0] != "199-43-8140"

    def test_phone_masked(self):
        result = self.transformer.transform(self._sample())
        df = result["telephone_numbers"]
        assert df["phone_number"].iloc[0] != "001-640-924-3637x268"

    def test_missing_dob_is_null(self):
        result = self.transformer.transform(self._sample())
        df = result["users"]
        assert pd.isna(df["dob"].iloc[1])

    def test_created_at_is_datetime(self):
        result = self.transformer.transform(self._sample())
        df = result["users"]
        assert "datetime" in str(df["created_at"].dtype)

    def test_phone_fk_integrity(self):
        result = self.transformer.transform(self._sample())
        user_ids = set(result["users"]["user_id"])
        for uid in result["telephone_numbers"]["user_id"]:
            assert uid in user_ids

    def test_job_fk_integrity(self):
        result = self.transformer.transform(self._sample())
        user_ids = set(result["users"]["user_id"])
        for uid in result["jobs_history"]["user_id"]:
            assert uid in user_ids

    def test_missing_user_id_skipped(self):
        data = self._sample()
        data.append({"created_at": "2020-01-01", "user_details": {}, "jobs_history": []})
        result = self.transformer.transform(data)
        assert len(result["users"]) == 2  # Only 2 valid records

    def test_job_end_nullable(self):
        result = self.transformer.transform(self._sample())
        df = result["jobs_history"]
        # Second job has no end date
        assert pd.isna(df["end"].iloc[1])
