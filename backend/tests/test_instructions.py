"""Arithmetic, logic and data-movement instructions executed on the CPU."""

import pytest
from helpers import flags, r, run_asm

from cpu16 import CPUStatus, FaultCode


@pytest.mark.parametrize("src, reg, value, fl", [
    # arithmetic
    ("MOV R1, #2\nMOV R2, #3\nADD R1, R2", 1, 5, ""),
    ("MOV R1, #0x7FFF\nADD R1, #1", 1, 0x8000, "NV"),
    ("MOV R1, #-1\nADD R1, #1", 1, 0, "ZC"),
    ("MOV R1, #10\nSUB R1, #3", 1, 7, ""),
    ("MOV R1, #3\nSUB R1, #5", 1, 0xFFFE, "CN"),
    ("MOV R1, #0x8000\nSUB R1, #1", 1, 0x7FFF, "V"),
    ("MOV R1, #300\nMUL R1, #200", 1, 60000, "N"),
    ("MOV R1, #300\nMUL R1, #300", 1, 90000 % 65536, "CV"),
    ("MOV R1, #100\nDIV R1, #7", 1, 14, ""),
    ("MOV R1, #5\nDIV R1, #10", 1, 0, "Z"),
    ("MOV R1, #0xFFFF\nINC R1", 1, 0, "ZC"),
    ("MOV R1, #0x7FFF\nINC R1", 1, 0x8000, "NV"),
    ("MOV R1, #0\nDEC R1", 1, 0xFFFF, "CN"),
    ("MOV R1, #1\nDEC R1", 1, 0, "Z"),
    # logic
    ("MOV R1, #0xF0F0\nAND R1, #0x0FF0", 1, 0x00F0, ""),
    ("MOV R1, #0xF000\nOR R1, #0x000F", 1, 0xF00F, "N"),
    ("MOV R1, #0xAAAA\nXOR R1, #0xAAAA", 1, 0, "Z"),
    ("MOV R1, #0\nNOT R1", 1, 0xFFFF, "N"),
    ("MOV R1, #0x8001\nSHL R1, #1", 1, 0x0002, "C"),
    ("MOV R1, #3\nMOV R2, #4\nSHL R1, R2", 1, 0x30, ""),
    ("MOV R1, #0x0003\nSHR R1, #1", 1, 0x0001, "C"),
    ("MOV R1, #0x8000\nSHR R1, #15", 1, 1, ""),
])
def test_alu_instructions(src, reg, value, fl):
    cpu = run_asm(src + "\nHALT")
    assert cpu.status is CPUStatus.HALTED
    assert r(cpu, reg) == value
    assert flags(cpu) == fl


def test_logic_clears_carry_and_overflow_left_by_arithmetic():
    cpu = run_asm("MOV R1, #0x7FFF\nADD R1, #0x8001\nAND R1, #0xFFFF\nHALT")  # ADD sets C
    assert flags(cpu) == "Z"


def test_cmp_sets_flags_without_writing_register():
    cpu = run_asm("MOV R1, #5\nCMP R1, #9\nHALT")
    assert r(cpu, 1) == 5 and flags(cpu) == "CN"


def test_mov_and_load_preserve_flags():
    cpu = run_asm("MOV R1, #1\nSUB R1, #1\nMOV R2, #7\nLOAD R3, [data]\nHALT\ndata: .word 9")
    assert flags(cpu) == "Z" and r(cpu, 2) == 7 and r(cpu, 3) == 9


def test_mov_register_to_register():
    cpu = run_asm("MOV R7, #0xBEEF\nMOV R0, R7\nHALT")
    assert r(cpu, 0) == 0xBEEF and r(cpu, 7) == 0xBEEF


def test_operating_on_same_register():
    cpu = run_asm("MOV R3, #21\nADD R3, R3\nHALT")
    assert r(cpu, 3) == 42


def test_negative_immediate_is_twos_complement():
    cpu = run_asm("MOV R1, #-5\nHALT")
    assert r(cpu, 1) == 0xFFFB


def test_divide_by_zero_faults_precisely():
    cpu = run_asm("MOV R1, #9\nMOV R2, #0\nDIV R1, R2\nHALT")
    assert cpu.status is CPUStatus.FAULTED and cpu.fault.code is FaultCode.DIVIDE_BY_ZERO
    assert r(cpu, 1) == 9 and cpu.regs.pc == 4 and cpu.regs.flags == 0  # DIV is at address 4


def test_out_writes_to_console():
    cpu = run_asm("MOV R1, #7\nOUT R1\nMOV R1, #-1\nOUT R1\nHALT")
    assert cpu.output == [7, 0xFFFF]


def test_every_register_is_independent():
    src = "\n".join(f"MOV R{i}, #{i * 11}" for i in range(8)) + "\nHALT"
    cpu = run_asm(src)
    assert [r(cpu, i) for i in range(8)] == [i * 11 for i in range(8)]


def test_alu_step_trace_shows_operands_and_result():
    cpu = run_asm("MOV R1, #2\nMOV R2, #3\nADD R1, R2\nHALT")
    rec = cpu.history[2]
    assert rec.text == "ADD R1, R2"
    labels = [e.label for e in rec.events]
    assert "ALU.A <- R1 (0x0002)" in labels and "ALU.B <- R2 (0x0003)" in labels
    assert "ALU: 0x0002 + 0x0003 = 0x0005" in labels
    assert rec.reg_changes["R1"] == (2, 5)
