"""Rate limiting service using Redis token bucket."""

import time
from dataclasses import dataclass

import redis.asyncio as redis

from app.core.config import settings


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""
    
    allowed: bool
    remaining: int
    reset_at: float


class RateLimiter:
    """Redis-based token bucket rate limiter."""
    
    def __init__(self):
        """Initialize the rate limiter."""
        self._redis: redis.Redis | None = None
    
    async def _get_redis(self) -> redis.Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            self._redis = redis.from_url(settings.redis_url)
        return self._redis
    
    async def check(
        self,
        key: str,
        max_requests: int,
        window_seconds: int,
    ) -> RateLimitResult:
        """Check if request is allowed under rate limit.
        
        Uses sliding window log algorithm.
        
        Args:
            key: Unique identifier (e.g., user_id, ip).
            max_requests: Maximum requests per window.
            window_seconds: Window size in seconds.
            
        Returns:
            RateLimitResult with allowed status and remaining.
        """
        client = await self._get_redis()
        now = time.time()
        window_start = now - window_seconds
        
        pipe = client.pipeline()
        
        # Remove old entries
        pipe.zremrangebyscore(key, 0, window_start)
        
        # Count current entries
        pipe.zcard(key)
        
        # Add current request
        pipe.zadd(key, {str(now): now})
        
        # Set expiry
        pipe.expire(key, window_seconds)
        
        results = await pipe.execute()
        current_count = results[1]
        
        allowed = current_count < max_requests
        remaining = max(0, max_requests - current_count - 1) if allowed else 0
        reset_at = now + window_seconds
        
        return RateLimitResult(
            allowed=allowed,
            remaining=remaining,
            reset_at=reset_at,
        )
    
    async def close(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()


# Singleton instance
rate_limiter = RateLimiter()


# Default limits by tier
RATE_LIMITS = {
    "free": {
        "api_global": (100, 60),  # 100 req/min
        "search": (20, 60),
        "rag": (10, 60),
        "upload": (5, 60),
    },
    "starter": {
        "api_global": (300, 60),
        "search": (60, 60),
        "rag": (30, 60),
        "upload": (15, 60),
    },
    "professional": {
        "api_global": (1000, 60),
        "search": (200, 60),
        "rag": (100, 60),
        "upload": (50, 60),
    },
    "enterprise": {
        "api_global": (5000, 60),
        "search": (1000, 60),
        "rag": (500, 60),
        "upload": (200, 60),
    },
}


async def check_rate_limit(
    key: str,
    endpoint_type: str = "api_global",
    tier: str = "free",
) -> RateLimitResult:
    """Check rate limit for a request.
    
    Args:
        key: Unique identifier (user_id, ip, org_id).
        endpoint_type: Type of endpoint (api_global, search, rag, upload).
        tier: User's subscription tier.
        
    Returns:
        RateLimitResult.
        
    Raises:
        HTTPException: If rate limit exceeded.
    """
    from fastapi import HTTPException, status
    
    limits = RATE_LIMITS.get(tier, RATE_LIMITS["free"])
    max_requests, window_seconds = limits.get(endpoint_type, (100, 60))
    
    result = await rate_limiter.check(
        key=f"rate:{endpoint_type}:{key}",
        max_requests=max_requests,
        window_seconds=window_seconds,
    )
    
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "RATE_LIMITED",
                "message": f"Rate limit exceeded. Try again in {int(result.reset_at - time.time())} seconds.",
                "retry_after": int(result.reset_at - time.time()),
            },
        )
    
    return result

