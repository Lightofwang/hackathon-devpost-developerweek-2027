"""ContractDiff FastAPI application entrypoint."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.diff_engine import SpecParseError, compute_diff
from app.examples import EXAMPLES
from app.mock_gen import generate_mock_responses

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="ContractDiff — OpenAPI 契约变更审查台",
    version="1.0.0",
    description="Local zero-cost OpenAPI 3.x / JSON Schema semantic diff & migration workbench.",
)


class DiffRequest(BaseModel):
    old: str = Field(..., description="Old OpenAPI 3.x or JSON Schema document")
    new: str = Field(..., description="New OpenAPI 3.x or JSON Schema document")
    format: Literal["auto", "yaml", "json"] = Field(
        default="auto", description="Input format: auto, yaml, or json"
    )


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Health check endpoint for run.json readiness probing."""
    return {"status": "ok", "service": "ContractDiff", "version": "1.0.0"}


@app.get("/api/examples")
def get_examples() -> dict[str, Any]:
    """Return built-in OpenAPI v1/v2 example pairs."""
    return {"examples": EXAMPLES}


@app.post("/api/diff")
def run_diff(payload: DiffRequest):
    """Parse old and new contracts, run semantic diff, and generate mock responses."""
    try:
        diff_result, new_doc = compute_diff(
            payload.old, payload.new, fmt=payload.format
        )
    except SpecParseError as exc:
        return JSONResponse(status_code=400, content=exc.to_dict())

    mock = generate_mock_responses(new_doc)
    return {
        **diff_result,
        "mock": mock,
    }


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index():
    """Serve single-page frontend."""
    return FileResponse(str(FRONTEND_DIR / "index.html"))
