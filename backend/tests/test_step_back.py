"""step_back must restore the machine exactly as it was before each instruction."""

import pytest
from fastapi.testclient import TestClient

from api.main import app

from cpu16 import CPU
from cpu16.assembler import assemble_or_raise
from helpers import load_asm
from programs import load_all


def snapshot(cpu: CPU) -> tuple:
    return (cpu.regs.snapshot(), dict(cpu.regs.internal), cpu.memory.dump(), list(cpu.output),
            cpu.status, cpu.fault, cpu.steps, cpu.cycles, len(cpu.history))


@pytest.mark.parametrize("program", load_all(), ids=lambda p: p["id"])
def test_undo_every_step_of_every_program(program):
    cpu = CPU()
    cpu.load_program(assemble_or_raise(program["source"]).image)
    states = [snapshot(cpu)]
    while cpu.step() is not None:
        states.append(snapshot(cpu))
    assert cpu.status.value == "HALTED"
    for expected in reversed(states[:-1]):
        assert cpu.step_back() is not None
        assert snapshot(cpu) == expected
    assert cpu.step_back() is None


def test_undo_fault_makes_cpu_runnable_again():
    cpu = load_asm("MOV R1, #4\nDIV R1, #0\nHALT")
    cpu.step()
    before = snapshot(cpu)
    rec = cpu.step()
    assert rec.fault and cpu.status.value == "FAULTED"
    cpu.step_back()
    assert snapshot(cpu) == before
    assert cpu.status.value == "READY" and cpu.fault is None


def test_redo_after_undo_gives_same_result():
    src = next(p for p in load_all() if p["id"] == "06_stack")["source"]
    cpu = CPU()
    cpu.load_program(assemble_or_raise(src).image)
    cpu.run(40)
    for _ in range(15):
        cpu.step_back()
    cpu.run()
    assert cpu.output == [50, 40, 30, 20, 10, 120]


def test_api_step_back():
    client = TestClient(app)
    sid = client.post("/api/sessions", json={}).json()["id"]
    client.post(f"/api/sessions/{sid}/assemble", json={"source": "MOV R1, #9\nSTORE [0x20], R1\nOUT R1\nHALT"})
    client.post(f"/api/sessions/{sid}/run", json={})
    body = client.post(f"/api/sessions/{sid}/step_back", json={"count": 3}).json()
    assert body["undone"] == 3 and body["history_left"] == 1
    assert body["memory_patch"] == [[0x20, 0]]
    assert body["state"]["status"] == "READY"
    assert body["state"]["output"] == []
    assert body["state"]["registers"]["R1"] == 9
    # more than is available: stops at the start
    body = client.post(f"/api/sessions/{sid}/step_back", json={"count": 5}).json()
    assert body["undone"] == 1 and body["history_left"] == 0 and body["state"]["registers"]["PC"] == 0
