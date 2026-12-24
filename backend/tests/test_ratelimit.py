import pytest
from fastapi import HTTPException

from app.core.ratelimit import RateLimiter


def test_limit_blocks_after_n_requests_per_key():
    limiter = RateLimiter(limit=2, window_seconds=60)
    limiter.check("1.2.3.4")
    limiter.check("1.2.3.4")
    with pytest.raises(HTTPException) as error:
        limiter.check("1.2.3.4")
    assert error.value.status_code == 429
    limiter.check("5.6.7.8")  # other clients are unaffected