"""HTTP API: sessions, assembling, stepping, running, breakpoints and memory sync."""

import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)

SUM = """\
        MOV R0, #0
        MOV R1, #3
loop:   ADD R0, R1
        DEC R1
        JNZ loop
        STORE [result], R0
        HALT
result: .word 0
"""


@pytest.fixture
def sid():
    res = client.post("/api/sessions", json={"memory_size": 1024, "stack_size": 64})
    assert res.status_code == 200
    body = res.json()
    assert body["state"]["status"] == "READY" and len(body["memory"]) == 1024
    return body["id"]


def post(sid, path, json=None):
    res = client.post(f"/api/sessions/{sid}/{path}", json=json)
    assert res.status_code == 200, res.text
    return res.json()


def test_isa_endpoint_lists_every_instruction():
    body = client.get("/api/isa").json()
    assert len(body["instructions"]) == 29
    add = next(i for i in body["instructions"] if i["mnemonic"] == "ADD")
    assert add["syntax"] == "ADD Rd, Rs|#imm" and add["modes"] == ["register", "immediate"]


def test_unknown_session_is_404():
    assert client.get("/api/sessions/nope/state").status_code == 404


def test_invalid_config_is_rejected():
    assert client.post("/api/sessions", json={"memory_size": 100}).status_code == 422
    assert client.post("/api/sessions", json={"memory_size": 256, "stack_size": 200}).status_code == 400


def test_assemble_success_loads_program(sid):
    body = post(sid, "assemble", {"source": SUM})
    assert body["ok"] and body["errors"] == [] and body["symbols"]["loop"] == 4
    assert body["memory"][:2] == [0x0801, 0]
    state = body["state"]
    assert state["program_loaded"] and state["line"] == 1
    assert state["next"]["text"] == "MOV R0, #0" and state["next"]["detail"] == "R0 ← 0"


def test_assemble_errors_do_not_replace_loaded_program(sid):
    post(sid, "assemble", {"source": SUM})
    body = post(sid, "assemble", {"source": "FOO\nADD R1"})
    assert not body["ok"] and [e["line"] for e in body["errors"]] == [1, 2]
    assert body["memory"] is None and body["state"]["next"]["text"] == "MOV R0, #0"


def test_program_too_big_for_memory(sid):
    body = post(sid, "assemble", {"source": ".space 2000\nHALT"})
    assert not body["ok"] and "memory has 1024" in body["errors"][0]["message"]


def test_step_returns_records_and_state(sid):
    post(sid, "assemble", {"source": SUM})
    body = post(sid, "step", {"count": 3})
    assert [r["text"] for r in body["records"]] == ["MOV R0, #0", "MOV R1, #3", "ADD R0, R1"]
    assert body["records"][2]["reg_changes"]["R0"] == [0, 3]
    assert body["state"]["registers"]["R0"] == 3 and body["state"]["steps"] == 3
    assert {"stage", "source", "dest", "bus", "value", "label"} <= set(body["records"][0]["events"][0])


def test_step_stops_at_halt(sid):
    post(sid, "assemble", {"source": "NOP\nHALT\nNOP"})
    body = post(sid, "step", {"count": 10})
    assert len(body["records"]) == 2 and body["state"]["status"] == "HALTED"
    assert post(sid, "step")["records"] == []


def test_run_to_halt_with_memory_patch(sid):
    post(sid, "assemble", {"source": SUM})
    body = post(sid, "run", {"max_steps": 1000})
    assert body["reason"] == "HALTED" and body["state"]["registers"]["R0"] == 6
    assert body["memory_patch"] == [[11, 6]]


def test_run_stops_at_breakpoint_and_resumes(sid):
    post(sid, "assemble", {"source": SUM})
    body = post(sid, "run", {"breakpoints": [5]})  # DEC R1
    assert body["reason"] == "BREAKPOINT" and body["state"]["registers"]["PC"] == 5
    body = post(sid, "run", {"breakpoints": [5]})
    assert body["reason"] == "BREAKPOINT" and body["state"]["registers"]["R1"] == 2
    body = post(sid, "run", {})
    assert body["reason"] == "HALTED"


def test_long_run_sends_full_memory_when_history_is_truncated(sid):
    post(sid, "assemble", {"source": "MOV R1, #9000\nloop: STORE [0x300], R1\nDEC R1\nJNZ loop\nHALT"})
    body = post(sid, "run", {"max_steps": 100_000})
    assert body["reason"] == "HALTED" and "memory" in body and len(body["records"]) == 100
    assert body["memory"][0x300] == 1


def test_reset_restores_program_data(sid):
    post(sid, "assemble", {"source": SUM})
    post(sid, "run", {})
    body = post(sid, "reset")
    assert body["memory"][11] == 0 and body["state"]["registers"]["R0"] == 0
    assert body["state"]["status"] == "READY" and body["state"]["steps"] == 0


def test_fault_is_reported(sid):
    post(sid, "assemble", {"source": "POP R0"})
    body = post(sid, "run", {})
    assert body["reason"] == "FAULTED"
    assert body["state"]["fault"]["code"] == "STACK_UNDERFLOW"
    assert body["records"][-1]["fault"]["code"] == "STACK_UNDERFLOW"


def test_next_instruction_detail_predicts_branch(sid):
    post(sid, "assemble", {"source": "MOV R0, #1\nJZ 0\nHALT"})
    body = post(sid, "step")
    assert body["state"]["next"]["detail"] == "jump to 0x0000 if Z=1; Z is 0, so it will not jump (falls through)"


def test_illegal_word_at_pc_is_described(sid):
    post(sid, "assemble", {"source": ".word 0xFC00"})
    nxt = client.get(f"/api/sessions/{sid}/state").json()["next"]
    assert nxt["valid"] is False and "undefined opcode" in nxt["error"]


def test_configure_memory_size(sid):
    post(sid, "assemble", {"source": SUM})
    body = post(sid, "config", {"memory_size": 2048, "stack_size": 128})
    assert len(body["memory"]) == 2048 and body["state"]["registers"]["SP"] == 2048
    assert body["memory"][0] == 0x0801  # program kept


def test_memory_endpoint(sid):
    post(sid, "assemble", {"source": SUM})
    body = client.get(f"/api/sessions/{sid}/memory", params={"start": 11, "length": 2}).json()
    assert body == {"start": 11, "words": [0, 0]}
