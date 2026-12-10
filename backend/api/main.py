"""FastAPI server for the CPU-16 emulator.

Run with ``python -m api`` (from the backend folder). If the frontend has been
built (frontend/dist), it is served from the same address.
"""

from __future__ import annotations

import secrets
import time
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cpu16 import EmulatorError
from programs import load_all
from cpu16.assembler import SYNTAX
from cpu16.isa import MODE_NAMES, SPECS, Flag, Mode

from .session import Session

MAX_SESSIONS = 32

app = FastAPI(title="CPU-16 Emulator API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_sessions: OrderedDict[str, Session] = OrderedDict()


# --------------------------------------------------------------------------- #
# Request models
# --------------------------------------------------------------------------- #
class ConfigRequest(BaseModel):
    memory_size: int = Field(4096, ge=256, le=65536)
    stack_size: int = Field(256, ge=16, le=32768)


class AssembleRequest(BaseModel):
    source: str = Field(..., max_length=500_000)


class StepRequest(BaseModel):
    count: int = Field(1, ge=1, le=10_000)


class RunRequest(BaseModel):
    max_steps: int = Field(100_000, ge=1, le=1_000_000)
    breakpoints: list[int] = Field(default_factory=list, max_length=1000)
    resume: bool = True  # False when continuing a batched run (see CPU.run)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _session(session_id: str) -> Session:
    session = _sessions.get(session_id)
    if session is None:
        raise HTTPException(404, "session not found (the server may have restarted)")
    _sessions.move_to_end(session_id)
    session.touched = time.monotonic()
    return session


def _call(session_id: str, fn, *args):
    session = _session(session_id)
    with session.lock:
        try:
            return fn(session, *args)
        except EmulatorError as exc:
            raise HTTPException(400, str(exc)) from None


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/isa")
def isa() -> dict:
    return {
        "instructions": [
            {"opcode": s.opcode.value, "mnemonic": s.mnemonic, "form": s.form.value,
             "syntax": f"{s.mnemonic} {SYNTAX[s.form]}".strip(), "category": s.category,
             "flags": s.flags, "summary": s.summary, "operation": s.operation,
             "modes": [MODE_NAMES[m] for m in sorted(s.modes)]}
            for s in SPECS.values()
        ],
        "modes": [{"value": m.value, "name": MODE_NAMES[m]} for m in Mode],
        "flags": [{"name": f.name, "bit": f.value.bit_length() - 1} for f in Flag],
    }


@app.get("/api/programs")
def programs() -> list[dict]:
    """The bundled sample programs: id, title, summary and source."""
    return load_all()


@app.post("/api/sessions")
def create_session(req: ConfigRequest | None = None) -> dict:
    req = req or ConfigRequest()
    try:
        session = Session(req.memory_size, req.stack_size)
    except EmulatorError as exc:
        raise HTTPException(400, str(exc)) from None
    while len(_sessions) >= MAX_SESSIONS:
        _sessions.popitem(last=False)
    session_id = secrets.token_urlsafe(12)
    _sessions[session_id] = session
    return {"id": session_id, "state": session.state(), "memory": session.memory()}


@app.get("/api/sessions/{session_id}/state")
def get_state(session_id: str) -> dict:
    return _call(session_id, lambda s: s.state())


@app.get("/api/sessions/{session_id}/memory")
def get_memory(session_id: str, start: int = 0, length: int = 65536) -> dict:
    return _call(session_id, lambda s: {"start": start, "words": s.memory(start, length)})


@app.post("/api/sessions/{session_id}/assemble")
def assemble(session_id: str, req: AssembleRequest) -> dict:
    return _call(session_id, lambda s: s.assemble(req.source))


@app.post("/api/sessions/{session_id}/step")
def step(session_id: str, req: StepRequest | None = None) -> dict:
    count = req.count if req else 1
    return _call(session_id, lambda s: s.step(count))


@app.post("/api/sessions/{session_id}/step_back")
def step_back(session_id: str, req: StepRequest | None = None) -> dict:
    count = req.count if req else 1
    return _call(session_id, lambda s: s.step_back(count))


@app.post("/api/sessions/{session_id}/run")
def run(session_id: str, req: RunRequest | None = None) -> dict:
    req = req or RunRequest()
    return _call(session_id, lambda s: s.run(req.max_steps, req.breakpoints, req.resume))


@app.post("/api/sessions/{session_id}/reset")
def reset(session_id: str) -> dict:
    return _call(session_id, lambda s: s.reset())


@app.post("/api/sessions/{session_id}/config")
def configure(session_id: str, req: ConfigRequest) -> dict:
    return _call(session_id, lambda s: s.configure(req.memory_size, req.stack_size))


# Serve the built frontend, if present, from the same origin.
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _DIST.is_dir():
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="frontend")
