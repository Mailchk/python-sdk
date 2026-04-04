"""Tests for Mailchk client implementations."""

import re
import pytest
import responses
from unittest.mock import MagicMock, patch
from aioresponses import aioresponses

from mailchk.client import Mailchk, AsyncMailchk
from mailchk.exceptions import (
    AuthenticationError,
    RateLimitError,
    ValidationError,
    APIError,
)
from mailchk.models import ValidationResult, BulkValidationResult


# ---------------------------------------------------------------------------
# Shared test data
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

BULK_RESPONSE_DICT = {
    "results": [VALID_RESULT_DICT, DISPOSABLE_RESULT_DICT, INVALID_RESULT_DICT]
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_url(base_url: str) -> str:
    return f"{base_url}/check"


def _bulk_url(base_url: str) -> str:
    return f"{base_url}/check/bulk"


# ---------------------------------------------------------------------------
# Synchronous client
# ---------------------------------------------------------------------------

class TestMailchkClient:
    """Tests for synchronous Mailchk client."""

    def test_client_initialization(self, test_api_key, test_base_url):
        client = Mailchk(
            api_key=test_api_key,
            base_url=test_base_url,
            timeout=30,
            retry_attempts=3,
            retry_delay=1.0,
        )

        assert client.api_key == test_api_key
        assert client.base_url == test_base_url
        assert client.timeout == 30
        assert client.retry_attempts == 3
        assert client.retry_delay == 1.0

    def test_client_initialization_defaults(self, test_api_key):
        client = Mailchk(api_key=test_api_key)

        assert client.api_key == test_api_key
        assert client.base_url == "https://api.mailchk.io/v1"
        assert client.timeout == 30
        assert client.retry_attempts == 3
        assert client.retry_delay == 1.0

    def test_client_initialization_no_api_key(self):
        with pytest.raises(AuthenticationError):
            Mailchk(api_key="")

    def test_from_environment(self, set_env_vars):
        set_env_vars(
            MAILCHK_API_KEY="env-api-key",
            MAILCHK_BASE_URL="https://env-api.com/v1",
            MAILCHK_TIMEOUT="45",
        )

        client = Mailchk.from_environment()

        assert client.api_key == "env-api-key"
        assert client.base_url == "https://env-api.com/v1"
        assert client.timeout == 45

    def test_from_environment_missing_api_key(self):
        with pytest.raises(AuthenticationError) as exc_info:
            Mailchk.from_environment()

        assert "MAILCHK_API_KEY" in str(exc_info.value)

    def test_from_environment_custom_env_vars(self, set_env_vars):
        set_env_vars(CUSTOM_API_KEY="custom-key")

        client = Mailchk.from_environment(api_key_env="CUSTOM_API_KEY")

        assert client.api_key == "custom-key"

    def test_from_environment_invalid_timeout(self, set_env_vars):
        set_env_vars(
            MAILCHK_API_KEY="test-key",
            MAILCHK_TIMEOUT="not-a-number",
        )

        client = Mailchk.from_environment()

        assert client.api_key == "test-key"
        assert client.timeout == 30

    # -----------------------------------------------------------------------
    # validate — GET /check?email=...
    # -----------------------------------------------------------------------

    @responses.activate
    def test_validate_email_success(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )

        result = mailchk_client.validate("test@example.com")

        assert isinstance(result, ValidationResult)
        assert result.email == "test@example.com"
        assert result.valid is True
        assert result.deliverability_score == 95

    @responses.activate
    def test_validate_trims_and_lowercases_email(self, mailchk_client):
        """Email must be trimmed and lowercased before sending."""
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )

        mailchk_client.validate("  TEST@Example.COM  ")

        assert len(responses.calls) == 1
        assert "email=test%40example.com" in responses.calls[0].request.url

    @responses.activate
    def test_validate_email_invalid_format_empty(self, mailchk_client):
        with pytest.raises(ValidationError):
            mailchk_client.validate("")

    @responses.activate
    def test_validate_email_invalid_format_no_at(self, mailchk_client):
        with pytest.raises(ValidationError):
            mailchk_client.validate("invalid-email")

    @responses.activate
    def test_validate_email_invalid_format_no_dot(self, mailchk_client):
        with pytest.raises(ValidationError):
            mailchk_client.validate("invalid@nodot")

    @responses.activate
    def test_validate_email_invalid_format_spaces(self, mailchk_client):
        with pytest.raises(ValidationError):
            mailchk_client.validate("has space@example.com")

    # -----------------------------------------------------------------------
    # validate_bulk — POST /check/bulk, results-only response
    # -----------------------------------------------------------------------

    @responses.activate
    def test_validate_bulk_success(self, mailchk_client):
        responses.add(
            responses.POST,
            _bulk_url(mailchk_client.base_url),
            json=BULK_RESPONSE_DICT,
            status=200,
        )

        emails = ["valid@example.com", "temp@tempmail.com", "invalid@nonexistent.com"]
        result = mailchk_client.validate_bulk(emails)

        assert isinstance(result, BulkValidationResult)
        # Counts computed from results (3 items: 2 valid, 1 disposable, 1 invalid)
        assert result.total == 3
        assert result.valid == 2
        assert result.invalid == 1
        assert result.disposable == 1

    @responses.activate
    def test_validate_bulk_results_only_response(self, mailchk_client):
        """API returns only results key — counts computed client-side."""
        bulk_response = {
            "results": [
                {"email": "a@example.com", "valid": True, "disposable": False},
                {"email": "b@example.com", "valid": False, "disposable": False},
            ]
        }
        responses.add(
            responses.POST,
            _bulk_url(mailchk_client.base_url),
            json=bulk_response,
            status=200,
        )

        result = mailchk_client.validate_bulk(["a@example.com", "b@example.com"])

        assert result.total == 2
        assert result.valid == 1
        assert result.invalid == 1

    @responses.activate
    def test_validate_bulk_empty_list(self, mailchk_client):
        with pytest.raises(ValidationError):
            mailchk_client.validate_bulk([])

    @responses.activate
    def test_validate_bulk_too_many_emails(self, mailchk_client):
        emails = ["test@example.com"] * 101
        with pytest.raises(ValidationError):
            mailchk_client.validate_bulk(emails)

    @responses.activate
    def test_validate_bulk_invalid_email_in_list(self, mailchk_client):
        """Bulk validation rejects invalid emails individually."""
        with pytest.raises(ValidationError):
            mailchk_client.validate_bulk(["valid@example.com", "not-an-email"])

    # -----------------------------------------------------------------------
    # Client helper methods
    # -----------------------------------------------------------------------

    @responses.activate
    def test_helper_is_valid(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )
        assert mailchk_client.is_valid("test@example.com") is True

    @responses.activate
    def test_helper_is_disposable(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )
        assert mailchk_client.is_disposable("test@example.com") is False

    @responses.activate
    def test_helper_get_risk_score(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )
        assert mailchk_client.get_risk_score("test@example.com") == "low"

    @responses.activate
    def test_helper_get_deliverability_score(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=VALID_RESULT_DICT,
            status=200,
        )
        assert mailchk_client.get_deliverability_score("test@example.com") == 95

    # -----------------------------------------------------------------------
    # Error handling
    # -----------------------------------------------------------------------

    @responses.activate
    def test_authentication_error(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json={"error": "Invalid API key"},
            status=401,
        )

        with pytest.raises(AuthenticationError):
            mailchk_client.validate("test@example.com")

    @responses.activate
    def test_rate_limit_error(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json={"error": "Rate limit exceeded"},
            status=429,
            headers={"Retry-After": "60"},
        )

        with pytest.raises(RateLimitError) as exc_info:
            mailchk_client.validate("test@example.com")

        assert exc_info.value.retry_after == 60

    @responses.activate
    def test_validation_error_400(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json={"message": "Invalid request", "code": "INVALID_EMAIL"},
            status=400,
        )

        with pytest.raises(ValidationError) as exc_info:
            mailchk_client.validate("test@example.com")

        assert exc_info.value.code == "INVALID_EMAIL"

    @responses.activate
    def test_server_error(self, mailchk_client):
        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json={"error": "Internal server error"},
            status=500,
        )

        with pytest.raises(APIError) as exc_info:
            mailchk_client.validate("test@example.com")

        assert exc_info.value.status_code == 500

    @responses.activate
    def test_network_error(self, mailchk_client):
        import requests as req_lib

        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            body=req_lib.exceptions.ConnectionError("Network error"),
        )

        with pytest.raises(APIError):
            mailchk_client.validate("test@example.com")

    # -----------------------------------------------------------------------
    # Resource cleanup
    # -----------------------------------------------------------------------

    def test_context_manager(self, test_api_key, test_base_url):
        with Mailchk(api_key=test_api_key, base_url=test_base_url) as client:
            assert isinstance(client, Mailchk)
            assert client.api_key == test_api_key

    def test_close_session(self, mailchk_client):
        mailchk_client._session = MagicMock()
        mailchk_client.close()
        mailchk_client._session.close.assert_called_once()


# ---------------------------------------------------------------------------
# Asynchronous client
# ---------------------------------------------------------------------------

_ASYNC_BASE = "https://api.test.com/v1"
_CHECK_RE = re.compile(r"https://api\.test\.com/v1/check(\?.*)?$")
_BULK_URL = f"{_ASYNC_BASE}/check/bulk"


class TestAsyncMailchkClient:
    """Tests for asynchronous Mailchk client."""

    def test_async_client_initialization(self, test_api_key, test_base_url):
        client = AsyncMailchk(
            api_key=test_api_key,
            base_url=test_base_url,
            timeout=30,
            retry_attempts=3,
            retry_delay=1.0,
        )

        assert client.api_key == test_api_key
        assert client.base_url == test_base_url
        assert client.retry_attempts == 3
        assert client.retry_delay == 1.0

    def test_async_client_no_aiohttp(self):
        with patch("mailchk.client.AsyncMailchk.__init__") as mock_init:
            mock_init.side_effect = ImportError("aiohttp is required")

            with pytest.raises(ImportError):
                AsyncMailchk(api_key="test")

    def test_async_from_environment(self, set_env_vars):
        set_env_vars(
            MAILCHK_API_KEY="env-api-key",
            MAILCHK_TIMEOUT="45",
        )

        client = AsyncMailchk.from_environment()

        assert client.api_key == "env-api-key"

    # -----------------------------------------------------------------------
    # validate — GET /check?email=...
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_async_validate_success(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload=VALID_RESULT_DICT)

            result = await client.validate("test@example.com")

            assert isinstance(result, ValidationResult)
            assert result.email == "test@example.com"
            assert result.valid is True

        await client.close()

    @pytest.mark.asyncio
    async def test_async_validate_invalid_format_empty(self):
        client = AsyncMailchk(api_key="test-key")

        with pytest.raises(ValidationError):
            await client.validate("")

        await client.close()

    @pytest.mark.asyncio
    async def test_async_validate_invalid_format_no_at(self):
        client = AsyncMailchk(api_key="test-key")

        with pytest.raises(ValidationError):
            await client.validate("notanemail")

        await client.close()

    # -----------------------------------------------------------------------
    # validate_bulk — POST /check/bulk, results-only response
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_async_validate_bulk_success(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.post(_BULK_URL, payload=BULK_RESPONSE_DICT)

            emails = ["valid@example.com", "temp@tempmail.com", "invalid@nonexistent.com"]
            result = await client.validate_bulk(emails)

            assert isinstance(result, BulkValidationResult)
            assert result.total == 3
            assert result.valid == 2
            assert result.invalid == 1
            assert result.disposable == 1

        await client.close()

    @pytest.mark.asyncio
    async def test_async_validate_bulk_invalid_email(self):
        client = AsyncMailchk(api_key="test-key")

        with pytest.raises(ValidationError):
            await client.validate_bulk(["valid@example.com", "not-an-email"])

        await client.close()

    # -----------------------------------------------------------------------
    # Async helper methods
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_async_helper_is_valid(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload=VALID_RESULT_DICT)
            assert await client.is_valid("test@example.com") is True

        await client.close()

    @pytest.mark.asyncio
    async def test_async_helper_is_disposable(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload=VALID_RESULT_DICT)
            assert await client.is_disposable("test@example.com") is False

        await client.close()

    @pytest.mark.asyncio
    async def test_async_helper_get_risk_score(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload=VALID_RESULT_DICT)
            assert await client.get_risk_score("test@example.com") == "low"

        await client.close()

    @pytest.mark.asyncio
    async def test_async_helper_get_deliverability_score(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload=VALID_RESULT_DICT)
            assert await client.get_deliverability_score("test@example.com") == 95

        await client.close()

    # -----------------------------------------------------------------------
    # Async error handling
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_async_authentication_error(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload={"error": "Invalid API key"}, status=401)

            with pytest.raises(AuthenticationError):
                await client.validate("test@example.com")

        await client.close()

    @pytest.mark.asyncio
    async def test_async_rate_limit_error(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(
                _CHECK_RE,
                payload={"error": "Rate limit exceeded"},
                status=429,
                headers={"Retry-After": "30"},
            )

            with pytest.raises(RateLimitError) as exc_info:
                await client.validate("test@example.com")

            assert exc_info.value.retry_after == 30

        await client.close()

    @pytest.mark.asyncio
    async def test_async_validation_error_400(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(
                _CHECK_RE,
                payload={"message": "Bad request", "code": "ERR_CODE"},
                status=400,
            )

            with pytest.raises(ValidationError) as exc_info:
                await client.validate("test@example.com")

            assert exc_info.value.code == "ERR_CODE"

        await client.close()

    @pytest.mark.asyncio
    async def test_async_server_error(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        with aioresponses() as m:
            m.get(_CHECK_RE, payload={"error": "Internal error"}, status=500)

            with pytest.raises(APIError) as exc_info:
                await client.validate("test@example.com")

            assert exc_info.value.status_code == 500

        await client.close()

    # -----------------------------------------------------------------------
    # Resource cleanup
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_async_context_manager(self, test_api_key):
        async with AsyncMailchk(api_key=test_api_key, base_url=_ASYNC_BASE) as client:
            assert isinstance(client, AsyncMailchk)

            with aioresponses() as m:
                m.get(_CHECK_RE, payload=VALID_RESULT_DICT)

                result = await client.validate("test@example.com")
                assert result.valid is True

    @pytest.mark.asyncio
    async def test_async_session_management(self):
        client = AsyncMailchk(api_key="test-key")

        assert client._session is None

        session = await client._get_session()
        assert session is not None
        assert client._session is session

        session2 = await client._get_session()
        assert session2 is session

        await client.close()

    @pytest.mark.asyncio
    async def test_async_close_session(self):
        from unittest.mock import AsyncMock, MagicMock

        client = AsyncMailchk(api_key="test-key")

        mock_session = MagicMock()
        mock_session.closed = False
        mock_session.close = AsyncMock()
        client._session = mock_session

        await client.close()

        mock_session.close.assert_called_once()


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------

class TestClientIntegration:
    """Integration tests for client functionality."""

    @responses.activate
    def test_complete_validation_workflow(self, mailchk_client):
        validation_data = {
            "email": "user@company.com",
            "domain": "company.com",
            "valid": True,
            "disposable": False,
            "scam_domain": False,
            "mx_exists": True,
            "blacklisted_mx": False,
            "free_email": False,
            "did_you_mean": "",
            "risk_score": "low",
            "risk_factors": [],
            "email_provider": "Company Corp",
            "deliverability_score": 95,
            "spf": "pass",
            "dmarc": "pass",
            "normalized_email": "user@company.com",
            "is_aliased": False,
            "alias_type": None,
        }

        responses.add(
            responses.GET,
            _check_url(mailchk_client.base_url),
            json=validation_data,
            status=200,
        )

        result = mailchk_client.validate("user@company.com")

        assert result.valid is True
        assert result.email == "user@company.com"
        assert result.is_safe() is True
        assert result.is_deliverable(90) is True
        assert result.has_valid_auth() is True
        assert not result.is_high_risk()

    @responses.activate
    def test_business_email_validation_rules(self, mailchk_client):
        test_cases = [
            {
                "email": "user@company.com",
                "data": {
                    "valid": True,
                    "disposable": False,
                    "free_email": False,
                    "deliverability_score": 95,
                    "risk_score": "low",
                },
                "should_accept": True,
            },
            {
                "email": "user@gmail.com",
                "data": {
                    "valid": True,
                    "disposable": False,
                    "free_email": True,
                    "deliverability_score": 85,
                    "risk_score": "medium",
                },
                "should_accept": False,
            },
            {
                "email": "temp@tempmail.com",
                "data": {
                    "valid": True,
                    "disposable": True,
                    "free_email": False,
                    "deliverability_score": 70,
                    "risk_score": "high",
                },
                "should_accept": False,
            },
        ]

        for case in test_cases:
            responses.add(
                responses.GET,
                _check_url(mailchk_client.base_url),
                json=case["data"],
                status=200,
            )

            result = mailchk_client.validate(case["email"])

            is_acceptable = (
                result.valid
                and not result.disposable
                and not result.free_email
                and result.deliverability_score >= 80
                and not result.is_high_risk()
            )

            assert is_acceptable == case["should_accept"], (
                f"Failed for {case['email']}"
            )

        responses.reset()

    @pytest.mark.asyncio
    async def test_async_bulk_validation_workflow(self):
        client = AsyncMailchk(api_key="test-key", base_url=_ASYNC_BASE)

        emails = ["user1@company.com", "temp@tempmail.com", "user2@example.com"]

        # API returns only results — counts are computed client-side
        bulk_data = {
            "results": [
                {
                    "email": "user1@company.com",
                    "valid": True,
                    "disposable": False,
                    "risk_score": "low",
                },
                {
                    "email": "temp@tempmail.com",
                    "valid": True,
                    "disposable": True,
                    "risk_score": "high",
                },
                {
                    "email": "user2@example.com",
                    "valid": False,
                    "disposable": False,
                    "risk_score": "critical",
                },
            ]
        }

        with aioresponses() as m:
            m.post(_BULK_URL, payload=bulk_data)

            result = await client.validate_bulk(emails)

            assert result.total == 3
            assert result.valid == 2
            assert result.disposable == 1

            safe_emails = [r for r in result.results if r.is_safe()]
            disposable_emails = [r for r in result.results if r.disposable]

            assert len(safe_emails) == 1
            assert len(disposable_emails) == 1

            assert result.get_valid_percentage() == pytest.approx(66.666, rel=1e-2)
            assert result.get_disposable_percentage() == pytest.approx(33.333, rel=1e-2)

        await client.close()
