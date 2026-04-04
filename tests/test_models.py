"""Tests for Mailchk data models."""

import pytest
from mailchk.models import ValidationResult, BulkValidationResult, MxRecord


class TestMxRecord:
    """Tests for MxRecord model."""

    def test_create_mx_record(self):
        """Test creating MxRecord from data."""
        data = {"exchange": "mail.example.com", "priority": 10}
        mx_record = MxRecord.from_dict(data)

        assert mx_record.exchange == "mail.example.com"
        assert mx_record.priority == 10

    def test_create_mx_record_missing_data(self):
        """Test creating MxRecord with missing data uses defaults."""
        data = {}
        mx_record = MxRecord.from_dict(data)

        assert mx_record.exchange == ""
        assert mx_record.priority == 0

    def test_mx_record_dataclass_behavior(self):
        """Test MxRecord dataclass behavior."""
        record1 = MxRecord("mail.example.com", 10)
        record2 = MxRecord("mail.example.com", 10)
        record3 = MxRecord("mail2.example.com", 20)

        assert record1 == record2
        assert record1 != record3
        assert str(record1) == "MxRecord(exchange='mail.example.com', priority=10)"


class TestValidationResult:
    """Tests for ValidationResult model."""

    def test_create_validation_result(self):
        """Test creating ValidationResult from API data."""
        data = {
            "email": "test@example.com",
            "domain": "example.com",
            "valid": True,
            "disposable": False,
            "scam_domain": False,
            "mx_exists": True,
            "mx_records": [{"exchange": "mail.example.com", "priority": 10}],
            "blacklisted_mx": False,
            "free_email": False,
            "did_you_mean": "",
            "risk_score": "low",
            "risk_factors": [],
            "email_provider": "Example Corp",
            "deliverability_score": 95,
            "spf": "pass",
            "dmarc": "pass",
            "normalized_email": "test@example.com",
            "is_aliased": False,
            "alias_type": None,
            "reason": None,
        }

        result = ValidationResult.from_dict(data)

        assert result.email == "test@example.com"
        assert result.domain == "example.com"
        assert result.valid is True
        assert result.disposable is False
        assert result.risk_score == "low"
        assert result.deliverability_score == 95
        assert len(result.mx_records) == 1
        assert result.mx_records[0].exchange == "mail.example.com"

    def test_create_validation_result_minimal_data(self):
        """Test creating ValidationResult with minimal data."""
        data = {}
        result = ValidationResult.from_dict(data)

        assert result.email == ""
        assert result.domain == ""
        assert result.valid is False
        assert result.disposable is False
        assert result.deliverability_score == 0
        assert result.mx_records == []
        assert result.risk_score == "low"

    def test_mx_records_absent_treated_as_empty(self):
        """mx_records omitted from response must be treated as empty list."""
        data = {"email": "test@example.com", "valid": True}
        result = ValidationResult.from_dict(data)
        assert result.mx_records == []

    def test_mx_records_null_treated_as_empty(self):
        """mx_records: null in response must be treated as empty list."""
        data = {"email": "test@example.com", "mx_records": None}
        result = ValidationResult.from_dict(data)
        assert result.mx_records == []

    def test_is_safe_method(self):
        """Test is_safe helper method."""
        safe_result = ValidationResult(
            email="test@example.com",
            domain="example.com",
            valid=True,
            disposable=False,
            scam_domain=False,
            mx_exists=True,
            blacklisted_mx=False,
            free_email=False,
            did_you_mean="",
            risk_score="low",
            risk_factors=[],
            email_provider="Example",
            deliverability_score=95,
            spf="pass",
            dmarc="pass",
            normalized_email="test@example.com",
            is_aliased=False,
        )

        assert safe_result.is_safe() is True

        medium_result = safe_result.__class__(
            **{**safe_result.__dict__, "risk_score": "medium"}
        )
        assert medium_result.is_safe() is True

        high_risk_result = safe_result.__class__(
            **{**safe_result.__dict__, "risk_score": "high"}
        )
        assert high_risk_result.is_safe() is False

        invalid_result = safe_result.__class__(
            **{**safe_result.__dict__, "valid": False}
        )
        assert invalid_result.is_safe() is False

    def test_is_high_risk_method(self):
        """Test is_high_risk helper method."""
        result = ValidationResult(
            email="test@example.com",
            domain="example.com",
            valid=True,
            disposable=False,
            scam_domain=False,
            mx_exists=True,
            blacklisted_mx=False,
            free_email=False,
            did_you_mean="",
            risk_score="low",
            risk_factors=[],
            email_provider="Example",
            deliverability_score=95,
            spf="pass",
            dmarc="pass",
            normalized_email="test@example.com",
            is_aliased=False,
        )

        assert result.is_high_risk() is False

        result.risk_score = "medium"
        assert result.is_high_risk() is False

        result.risk_score = "high"
        assert result.is_high_risk() is True

        result.risk_score = "critical"
        assert result.is_high_risk() is True

    def test_is_deliverable_method(self):
        """Test is_deliverable helper method."""
        result = ValidationResult(
            email="test@example.com",
            domain="example.com",
            valid=True,
            disposable=False,
            scam_domain=False,
            mx_exists=True,
            blacklisted_mx=False,
            free_email=False,
            did_you_mean="",
            risk_score="low",
            risk_factors=[],
            email_provider="Example",
            deliverability_score=75,
            spf="pass",
            dmarc="pass",
            normalized_email="test@example.com",
            is_aliased=False,
        )

        assert result.is_deliverable() is True
        assert result.is_deliverable(50) is True
        assert result.is_deliverable(80) is False
        assert result.is_deliverable(70) is True

        result.deliverability_score = 0
        assert result.is_deliverable() is False
        assert result.is_deliverable(0) is True

    def test_has_valid_auth_method(self):
        """Test has_valid_auth helper method."""
        result = ValidationResult(
            email="test@example.com",
            domain="example.com",
            valid=True,
            disposable=False,
            scam_domain=False,
            mx_exists=True,
            blacklisted_mx=False,
            free_email=False,
            did_you_mean="",
            risk_score="low",
            risk_factors=[],
            email_provider="Example",
            deliverability_score=95,
            spf="pass",
            dmarc="pass",
            normalized_email="test@example.com",
            is_aliased=False,
        )

        assert result.has_valid_auth() is True

        result.spf = "fail"
        assert result.has_valid_auth() is False

        result.spf = "pass"
        result.dmarc = "fail"
        assert result.has_valid_auth() is False

        result.spf = "fail"
        result.dmarc = "fail"
        assert result.has_valid_auth() is False

        result.spf = "none"
        result.dmarc = "none"
        assert result.has_valid_auth() is False


class TestBulkValidationResult:
    """Tests for BulkValidationResult model."""

    def test_counts_always_computed_from_results(self):
        """Counts must always be computed from results regardless of response fields."""
        data = {
            # These fields are present in the response but must be ignored
            "total": 99,
            "valid": 99,
            "invalid": 99,
            "disposable": 99,
            "results": [
                {"email": "valid@example.com", "valid": True, "disposable": False},
                {"email": "temp@tempmail.com", "valid": True, "disposable": True},
                {"email": "invalid@fake.com", "valid": False, "disposable": False},
            ],
        }

        result = BulkValidationResult.from_dict(data)

        assert result.total == 3
        assert result.valid == 2
        assert result.invalid == 1
        assert result.disposable == 1

    def test_counts_computed_when_response_only_has_results(self):
        """API returns only results key — counts computed from results list."""
        data = {
            "results": [
                {"email": "valid1@example.com", "valid": True, "disposable": False},
                {"email": "valid2@example.com", "valid": True, "disposable": False},
                {"email": "temp@tempmail.com", "valid": True, "disposable": True},
                {"email": "invalid@fake.com", "valid": False, "disposable": False},
            ]
        }

        result = BulkValidationResult.from_dict(data)

        assert result.total == 4
        assert result.valid == 3
        assert result.invalid == 1
        assert result.disposable == 1

    def test_empty_results(self):
        """Empty results list yields all-zero counts."""
        result = BulkValidationResult.from_dict({"results": []})

        assert result.total == 0
        assert result.valid == 0
        assert result.invalid == 0
        assert result.disposable == 0

    def test_get_valid_percentage(self):
        """Test get_valid_percentage helper."""
        result = BulkValidationResult.from_dict({
            "results": [
                {"email": "a@example.com", "valid": True, "disposable": False},
                {"email": "b@example.com", "valid": True, "disposable": False},
                {"email": "c@example.com", "valid": False, "disposable": False},
                {"email": "d@example.com", "valid": False, "disposable": False},
            ]
        })

        assert result.get_valid_percentage() == 50.0

    def test_get_disposable_percentage(self):
        """Test get_disposable_percentage helper."""
        result = BulkValidationResult.from_dict({
            "results": [
                {"email": "a@example.com", "valid": True, "disposable": True},
                {"email": "b@example.com", "valid": True, "disposable": False},
                {"email": "c@example.com", "valid": True, "disposable": False},
                {"email": "d@example.com", "valid": True, "disposable": False},
            ]
        })

        assert result.get_disposable_percentage() == 25.0

    def test_percentage_methods_with_empty_results(self):
        """Percentage helpers return 0.0 when total is zero."""
        result = BulkValidationResult.from_dict({"results": []})

        assert result.get_valid_percentage() == 0.0
        assert result.get_disposable_percentage() == 0.0

    def test_results_parsed_correctly(self):
        """Individual ValidationResult objects parsed from results list."""
        data = {
            "results": [
                {
                    "email": "valid@example.com",
                    "valid": True,
                    "disposable": False,
                    "deliverability_score": 95,
                },
                {
                    "email": "temp@tempmail.com",
                    "valid": True,
                    "disposable": True,
                    "deliverability_score": 60,
                },
                {
                    "email": "invalid@fake.com",
                    "valid": False,
                    "disposable": False,
                    "deliverability_score": 0,
                },
            ]
        }

        result = BulkValidationResult.from_dict(data)

        assert len(result.results) == 3
        assert result.results[0].email == "valid@example.com"
        assert result.results[1].disposable is True
        assert result.results[2].valid is False
