"""Test configuration and fixtures for Mailchk SDK tests."""

import os
import pytest

from mailchk import Mailchk, AsyncMailchk
from mailchk.models import ValidationResult, BulkValidationResult


@pytest.fixture(autouse=True)
def reset_config_globals():
    """Reset config module globals before each test to prevent state leakage."""
    import mailchk.config as cfg
    cfg._default_client = None
    cfg._default_async_client = None
    yield
    cfg._default_client = None
    cfg._default_async_client = None


@pytest.fixture(autouse=True)
def clear_env_vars():
    """Clear environment variables before each test."""
    env_vars = [
        "MAILCHK_API_KEY",
        "MAILCHK_BASE_URL",
        "MAILCHK_TIMEOUT",
        "MAILCHK_RETRY_ATTEMPTS",
        "MAILCHK_RETRY_DELAY",
    ]

    original_values = {}
    for var in env_vars:
        original_values[var] = os.environ.get(var)
        if var in os.environ:
            del os.environ[var]

    yield

    for var, value in original_values.items():
        if value is not None:
            os.environ[var] = value


@pytest.fixture
def test_api_key():
    """Test API key fixture."""
    return "test-api-key-12345"


@pytest.fixture
def test_base_url():
    """Test base URL fixture."""
    return "https://api.test.com/v1"


@pytest.fixture
def mailchk_client(test_api_key, test_base_url):
    """Create a test Mailchk client."""
    return Mailchk(
        api_key=test_api_key,
        base_url=test_base_url,
        timeout=30,
        retry_attempts=2,
        retry_delay=0.1,
    )


@pytest.fixture
async def async_mailchk_client(test_api_key, test_base_url):
    """Create a test AsyncMailchk client."""
    client = AsyncMailchk(
        api_key=test_api_key,
        base_url=test_base_url,
        timeout=30,
        retry_attempts=2,
        retry_delay=0.1,
    )
    yield client
    await client.close()


# ---------------------------------------------------------------------------
# Canonical response dicts (JSON-serialisable, match API spec)
# ---------------------------------------------------------------------------

VALID_RESULT_DICT = {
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
    "reason": None,
    "email_provider": "Example Corp",
    "deliverability_score": 95,
    "spf": "pass",
    "dmarc": "pass",
    "normalized_email": "test@example.com",
    "is_aliased": False,
    "alias_type": None,
}

DISPOSABLE_RESULT_DICT = {
    "email": "temp@tempmail.com",
    "domain": "tempmail.com",
    "valid": True,
    "disposable": True,
    "scam_domain": False,
    "mx_exists": True,
    "mx_records": [],
    "blacklisted_mx": False,
    "free_email": False,
    "did_you_mean": "",
    "risk_score": "high",
    "risk_factors": ["disposable_provider"],
    "reason": None,
    "email_provider": "TempMail",
    "deliverability_score": 60,
    "spf": "none",
    "dmarc": "none",
    "normalized_email": "temp@tempmail.com",
    "is_aliased": False,
    "alias_type": None,
}

INVALID_RESULT_DICT = {
    "email": "invalid@nonexistent.com",
    "domain": "nonexistent.com",
    "valid": False,
    "disposable": False,
    "scam_domain": False,
    "mx_exists": False,
    "mx_records": [],
    "blacklisted_mx": False,
    "free_email": False,
    "did_you_mean": "invalid@nonexistent.org",
    "risk_score": "critical",
    "risk_factors": ["no_mx_record"],
    "reason": "Domain does not exist",
    "email_provider": None,
    "deliverability_score": 0,
    "spf": "none",
    "dmarc": "none",
    "normalized_email": "invalid@nonexistent.com",
    "is_aliased": False,
    "alias_type": None,
}

# Bulk API response: only "results" key (counts are computed client-side)
BULK_RESPONSE_DICT = {
    "results": [VALID_RESULT_DICT, DISPOSABLE_RESULT_DICT, INVALID_RESULT_DICT]
}


@pytest.fixture
def mock_validation_result():
    """Mock ValidationResult for testing."""
    return ValidationResult.from_dict(VALID_RESULT_DICT)


@pytest.fixture
def mock_disposable_result():
    """Mock ValidationResult for disposable email."""
    return ValidationResult.from_dict(DISPOSABLE_RESULT_DICT)


@pytest.fixture
def mock_invalid_result():
    """Mock ValidationResult for invalid email."""
    return ValidationResult.from_dict(INVALID_RESULT_DICT)


@pytest.fixture
def mock_bulk_result():
    """Mock BulkValidationResult for testing."""
    return BulkValidationResult.from_dict(BULK_RESPONSE_DICT)


@pytest.fixture
def set_env_vars():
    """Fixture to set environment variables for testing."""
    def _set_env_vars(**kwargs):
        for key, value in kwargs.items():
            os.environ[key] = str(value)
    return _set_env_vars
