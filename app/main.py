"""HTTP endpoints and input limits."""
import asyncio
from typing import Annotated

from fastapi import Body, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import StringConstraints

from app import analyzer, llm

MAX_BYTES, MAX_LINES, MAX_LINE_LENGTH, MAX_LLM_CALLS = 1_000_000, 1000, 2000, 10
Line = Annotated[str, StringConstraints(max_length=MAX_LINE_LENGTH)]
app = FastAPI(title="AI Server Log Analyzer")


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    """Refuse large bodies before reading them; a POST must declare its length."""
    length = request.headers.get("content-length", "")
    if request.method == "POST" and not (length.isdigit() and int(length) <= MAX_BYTES):
        return JSONResponse({"detail": "Body too large or Content-Length missing"}, 413)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, error: RequestValidationError):
    """Never echo the input: the default handler does, and can crash and log it."""
    details = [{"loc": e["loc"], "msg": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": details}, 422)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
async def analyze(logs: Annotated[list[Line], Body(min_length=1, max_length=MAX_LINES)]):
    incidents = analyzer.categorize(analyzer.parse(logs))
    top = incidents[:MAX_LLM_CALLS]  # caps cost and time; the rest get null fields
    answers = await asyncio.gather(*(llm.explain(i["message"]) for i in top))
    answers += [llm.NO_ANSWER] * (len(incidents) - len(top))
    return [incident | answer for incident, answer in zip(incidents, answers, strict=True)]
