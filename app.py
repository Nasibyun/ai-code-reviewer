"""Single-origin API and compiled workspace."""

import os
from collections import deque
from pathlib import Path
from time import monotonic
from typing import Literal

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from src.ai import enrich, propose
from src.engine import analyze
from src.formatting import FormatError, format_code
from src.rules import LANGUAGES, RULES, WEIGHTS

BASE = Path(__file__).resolve().parent
DIST = BASE / "dist"
load_dotenv(BASE / ".env")
app = FastAPI(
    title="CodeLens", version="2.4.1", docs_url=None, redoc_url=None, openapi_url=None
)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
ai_requests = deque()


class Review(BaseModel):
    code: str = Field(min_length=1, max_length=60000)
    language: str = "python"
    filename: str = Field(default="", max_length=255)
    ai: bool = False
    problem: str = Field(default="", max_length=5000)

    @model_validator(mode="after")
    def validate_input(self):
        self.code = self.code.replace("\r\n", "\n").replace("\r", "\n")
        if (
            self.language not in LANGUAGES
            or not self.code.strip()
            or "\x00" in self.code
            or self.code.count("\n") >= 2500
            or max(map(len, self.code.split("\n"))) > 3000
        ):
            raise ValueError("Invalid source")
        return self


def error(message, status):
    return JSONResponse({"detail": message}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST":
        if (
            request.headers.get("content-type", "").split(";")[0].lower()
            != "application/json"
        ):
            return error("Send JSON.", 415)
        length = request.headers.get("content-length", "")
        if not length.isdigit() or len(length) > 7 or int(length) > 400000:
            return error("Request too large or missing length.", 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; img-src 'self' data:; font-src 'self' data:"
    )
    if not request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return error(
        "Choose a supported language and provide 1–60,000 characters, up to 2,500 lines and 3,000 characters per line.",
        422,
    )


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version}


@app.get("/api/config")
def config():
    return {
        "languages": LANGUAGES,
        "rules": RULES,
        "weights": WEIGHTS,
        "ai": bool(os.getenv("GOOGLE_API_KEY")),
    }


LIMIT_MESSAGE = "Gemini request limit reached. Retry in a minute."


def reserve_ai_request():
    now = monotonic()
    while ai_requests and now - ai_requests[0] > 60:
        ai_requests.popleft()
    if len(ai_requests) >= 10:
        return False
    ai_requests.append(now)
    return True


@app.post("/api/format")
def format_source(data: Review):
    try:
        return {"code": format_code(data.code, data.language)}
    except FormatError as exc:
        return error(str(exc), 422)


class SolutionRequest(Review):
    ai: Literal[True] = Field(...)
    review: str = Field(min_length=1, max_length=5000, pattern=r"\S")


@app.post("/api/solution")
async def solution(data: SolutionRequest):
    if not data.problem.strip():
        return error(
            "Describe what the solution must do or use Format code to keep the current calculation.",
            422,
        )
    if not reserve_ai_request():
        return error(LIMIT_MESSAGE, 429)
    result = await propose(
        data.code, data.language, data.filename, data.problem, data.review
    )
    if "data" not in result:
        status = {"quota": 429, "timeout": 504, "configuration": 503}.get(
            result["aiStatus"], 502
        )
        return error(result["notice"], status)
    return result["data"]


@app.post("/review")
@app.post("/api/review")
async def review(data: Review):
    started = monotonic()
    result = await run_in_threadpool(analyze, data.code, data.language, data.filename)
    if data.ai and any(i["rule"] == "SYN001" for i in result["issues"]):
        result.update(
            aiStatus="skipped",
            notice="Check the language selector and syntax first. No code was sent to Gemini.",
        )
    elif data.ai:
        if reserve_ai_request():
            result = await enrich(
                result, data.code, data.filename, problem=data.problem
            )
        else:
            result.update(aiStatus="rate", notice=LIMIT_MESSAGE)
    result["duration"] = max(1, round((monotonic() - started) * 1000))
    return result


@app.get("/")
def index():
    return FileResponse(DIST / "index.html")


app.mount(
    "/assets", StaticFiles(directory=DIST / "assets", check_dir=False), name="assets"
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")))
