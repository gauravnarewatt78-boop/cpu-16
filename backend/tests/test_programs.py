"""Every bundled sample program assembles, halts cleanly and prints the expected values."""

import pytest

from cpu16 import CPU
from cpu16.assembler import assemble
from programs import CATALOG, load_all

EXPECTED = {
    "01_arithmetic": [1545, 0xFE39, 0x8000, 0, 2, 0],
    "02_multiply": [5535, 1],
    "03_fibonacci": [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377],
    "04_sort": [1, 7, 15, 23, 42, 64, 99, 300],
    "05_branching": [3, 2, 5, 50],
    "06_stack": [50, 40, 30, 20, 10, 120],
    "07_calculator": [5555, 42, 1000, 142, 6, 0xEEEE],
}


def test_catalog_complete():
    assert [p["id"] for p in load_all()] == [c[0] for c in CATALOG] == list(EXPECTED)


@pytest.mark.parametrize("program", load_all(), ids=lambda p: p["id"])
def test_program_runs(program):
    result = assemble(program["source"])
    assert result.ok, [str(e) for e in result.errors]
    cpu = CPU()
    cpu.load_program(result.image)
    cpu.run(200_000)
    assert cpu.status.value == "HALTED", cpu.fault
    assert cpu.output == EXPECTED[program["id"]]
    assert cpu.regs.sp == cpu.config.memory_size  # stack balanced at exit


def test_fibonacci_array_in_memory():
    src = next(p for p in load_all() if p["id"] == "03_fibonacci")["source"]
    result = assemble(src)
    cpu = CPU()
    cpu.load_program(result.image)
    cpu.run()
    base = result.symbols["fib"]
    assert [cpu.memory.read(base + i) for i in range(15)] == EXPECTED["03_fibonacci"]


def test_programs_endpoint():
    from fastapi.testclient import TestClient

    from api.main import app

    body = TestClient(app).get("/api/programs").json()
    assert [p["id"] for p in body] == list(EXPECTED)
    assert all(p["title"] and p["source"].strip() for p in body)
