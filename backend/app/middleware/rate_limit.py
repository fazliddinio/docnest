"""Rate limiting middleware for FastAPI."""

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.deps import get_client_ip
from app.services.rate_limit import check_rate_limit, RateLimitResult


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware to apply rate limiting to all requests."""
    
    async def dispatch(self, request: Request, call_next):
        """Apply rate limiting to the request."""
        # Skip rate limiting for health checks and docs
        if request.url.path in [
            "/health/live",
            "/health/ready",
            "/health",
            "/api/v1/health",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/metrics",
            "/",
        ]:
            return await call_next(request)
        
        # Get client identifier
        client_ip = get_client_ip(request)
        user_id = None
        
        # Try to get user ID from token if authenticated
        # Note: We can't easily get user here without full auth flow
        # So we'll use IP-based rate limiting for now
        # In production, you'd want to decode JWT token to get user_id
        user_id = None
        
        # Use user_id if available, otherwise IP
        identifier = user_id or client_ip or "anonymous"
        
        # Determine endpoint type
        endpoint_type = "api_global"
        if "/search" in request.url.path:
            endpoint_type = "search"
        elif "/rag" in request.url.path:
            endpoint_type = "rag"
        elif "/documents" in request.url.path and request.method == "POST":
            endpoint_type = "upload"
        
        # Get tier (default to free, should be fetched from user/org in production)
        tier = "free"
        
        try:
            # Check rate limit
            result = await check_rate_limit(
                key=identifier,
                endpoint_type=endpoint_type,
                tier=tier,
            )
            
            # Add rate limit headers
            response = await call_next(request)
            response.headers["X-RateLimit-Limit"] = str(result.remaining + (1 if result.allowed else 0))
            response.headers["X-RateLimit-Remaining"] = str(result.remaining)
            response.headers["X-RateLimit-Reset"] = str(int(result.reset_at))
            
            return response
            
        except HTTPException as e:
            if e.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content=e.detail,
                    headers={
                        "Retry-After": str(e.detail.get("retry_after", 60)),
                    },
                )
            raise
        except Exception:
            # If rate limiting fails, allow request (fail open)
            return await call_next(request)


