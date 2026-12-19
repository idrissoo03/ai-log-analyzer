"""Metrics, JSON logs and tracing. Submitted log content is never recorded here."""
import os
import time
import uuid

import structlog
from fastapi.responses import JSONResponse
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import Counter, Histogram

REQUESTS = Counter("http_requests", "HTTP requests", ["path", "status"])
LATENCY = Histogram("http_request_seconds", "Response time", ["path"])
INCIDENTS = Counter("incidents", "Incidents found", ["category"])
LLM_LATENCY = Histogram("llm_seconds", "LLM latency")
LLM_FAILURES = Counter("llm_failures", "Failed LLM calls")
provider = TracerProvider()
if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
tracer = provider.get_tracer("log-analyzer")
structlog.configure(processors=[structlog.contextvars.merge_contextvars, structlog.processors.add_log_level,
                                structlog.processors.TimeStamper(fmt="iso"), structlog.processors.JSONRenderer()])
log = structlog.get_logger()

async def observe(request, call_next):  # size limit, span, JSON log line and metrics
    path = request.url.path if request.url.path in ("/analyze", "/health", "/metrics") else "other"
    with tracer.start_as_current_span(f"{request.method} {path}") as span:
        request_id, start = uuid.uuid4().hex, time.perf_counter()
        trace_id = f"{span.get_span_context().trace_id:032x}"
        structlog.contextvars.bind_contextvars(request_id=request_id, trace_id=trace_id)
        try:
            length = request.headers.get("content-length", "")  # a POST must declare a size we accept
            if request.method == "POST" and not (length.isdigit() and int(length) <= 1_000_000):
                response = JSONResponse({"detail": "Body too large or Content-Length missing"}, 413)
            else:
                response = await call_next(request)
        except Exception as error:  # log the type only: messages could quote the input
            log.error("unhandled_error", error=type(error).__name__)
            response = JSONResponse({"detail": "Internal server error"}, 500)
        LATENCY.labels(path).observe(seconds := time.perf_counter() - start)
        REQUESTS.labels(path, response.status_code).inc()
        log.info("request", method=request.method, path=path, status=response.status_code, ms=round(seconds * 1000, 1))
        response.headers.update({"X-Request-ID": request_id, "X-Content-Type-Options": "nosniff",
                                 "Cross-Origin-Resource-Policy": "same-origin", "Cache-Control": "no-store"})
        return response
