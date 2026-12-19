"""HTTP endpoints and input limits."""
import asyncio
from typing import Annotated

from fastapi import Body, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import StringConstraints

from app import analyzer, llm, telemetry

MAX_LINES, MAX_LINE_LENGTH, MAX_LLM_CALLS = 1000, 2000, 10
Line = Annotated[str, StringConstraints(max_length=MAX_LINE_LENGTH)]
app = FastAPI(title="AI Server Log Analyzer")
app.middleware("http")(telemetry.observe)

@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, error: RequestValidationError):  # never echo or log the input
    return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in error.errors()]}, 422)

@app.get("/health")
def health():
    return {"status": "ok"}
@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.post("/analyze")
async def analyze(logs: Annotated[list[Line], Body(min_length=1, max_length=MAX_LINES)]):
    errors = telemetry.tracer.start_as_current_span("parse")(analyzer.parse)(logs)
    incidents = telemetry.tracer.start_as_current_span("categorize")(analyzer.categorize)(errors)
    for incident in incidents:
        telemetry.INCIDENTS.labels(incident["category"]).inc()
    top = incidents[:MAX_LLM_CALLS]  # caps cost and time; the rest get null fields
    answers = await asyncio.gather(*(llm.explain(i["message"]) for i in top))
    answers += [llm.NO_ANSWER] * (len(incidents) - len(top))
    return [incident | answer for incident, answer in zip(incidents, answers, strict=True)]
