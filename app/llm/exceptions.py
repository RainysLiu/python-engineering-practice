class LLMError(Exception):
    """Base exception for LLM-related errors."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request times out."""


class LLMConnectionError(LLMError):
    """Raised when the LLM service cannot be reached."""


class LLMRateLimitError(LLMError):
    """Raised when the LLM provider rate limit is exceeded."""


class LLMAuthenticationError(LLMError):
    """Raised when LLM provider authentication fails."""


class LLMResponseError(LLMError):
    """Raised when the LLM response is empty or invalid."""
