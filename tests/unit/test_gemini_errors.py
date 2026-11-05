from google.genai import errors

from shilex.ai.provider import ProviderAuthError, ProviderConfigError, ProviderDisconnected
from shilex.ai.providers.gemini_live.provider import _classify


def test_live_bad_key_is_not_retryable():
    exc = errors.APIError(1007, "API key not valid. Please pass a valid API key.", None)
    err = _classify(exc)
    assert isinstance(err, ProviderAuthError) and not err.retryable
    assert err.user_message == "Gemini rejected the API key."


def test_live_unknown_model_is_config_error():
    exc = errors.APIError(1008, "models/xyz is not found for API version v1beta", None)
    assert isinstance(_classify(exc), ProviderConfigError)


def test_other_live_errors_are_retryable():
    exc = errors.APIError(1011, "Internal error encountered.", None)
    err = _classify(exc)
    assert isinstance(err, ProviderDisconnected) and err.retryable


def test_http_errors():
    assert isinstance(
        _classify(errors.ClientError(403, "PERMISSION_DENIED", None)), ProviderAuthError
    )
    assert _classify(errors.ServerError(503, "unavailable", None)).retryable


def test_quota_is_not_retryable_and_explains():
    from shilex.ai.provider import ProviderQuotaError

    exc = errors.APIError(1011, "You exceeded your current quota, please check your plan", None)
    err = _classify(exc)
    assert isinstance(err, ProviderQuotaError) and not err.retryable
    assert "Web search" in err.user_message
