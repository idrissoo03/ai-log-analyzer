"""Prometheus metrics and the request size limit."""
import time

from fastapi.responses import JSONResponse
from prometheus_client import Counter, Histogram

REQUESTS = Counter("http_requests", "HTTP requests", ["path", "status"])
LATENCY = Histogram("http_request_seconds", "Response time", ["path"])
INCIDENTS = Counter("incidents", "Incidents found", ["category"])
LLM_LATENCY = Histogram("llm_seconds", "LLM latency")
LLM_FAILURES = Counter("llm_failures", "Failed LLM calls")

async def observe(request, call_next):  # size limit and metrics
    path = request.url.path if request.url.path in ("/analyze", "/health", "/metrics") else "other"
    start = time.perf_counter()
    try:
        length = request.headers.get("content-length", "")  # a POST must declare a size we accept
        if request.method == "POST" and not (length.isdigit() and int(length) <= 1_000_000):
            response = JSONResponse({"detail": "Body too large or Content-Length missing"}, 413)
        else:
            response = await call_next(request)
    except Exception:  # never let a traceback quote the input
        response = JSONResponse({"detail": "Internal server error"}, 500)
    LATENCY.labels(path).observe(time.perf_counter() - start)
    REQUESTS.labels(path, response.status_code).inc()
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
