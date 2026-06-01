from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from loguru import logger


def with_retry(max_attempts=3, min_wait=1, max_wait=60, exceptions=(Exception,)):
    """Decorator for retrying failed operations with exponential backoff."""
    return retry(
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=1, min=min_wait, max=max_wait),
        retry=retry_if_exception_type(exceptions),
        before_sleep=lambda retry_state: logger.warning(
            f"Retry {retry_state.attempt_number}/{max_attempts} after error: {retry_state.outcome.exception()}"
        ),
    )
