"""Conditional and unconditional control flow."""

import pytest
from helpers import r, run_asm

from cpu16 import CPUStatus

# Each case: setup that leaves flags in a known state, branch, expected taken?
CASES = [
    ("MOV R0, #1\nSUB R0, #1", "JZ", True),     # Z=1
    ("MOV R0, #2\nSUB R0, #1", "JZ", False),
    ("MOV R0, #2\nSUB R0, #1", "JNZ", True),
    ("MOV R0, #1\nSUB R0, #1", "JNZ", False),
    ("MOV R0, #1\nSUB R0, #2", "JC", True),     # borrow
    ("MOV R0, #2\nSUB R0, #1", "JC", False),
    ("MOV R0, #2\nSUB R0, #1", "JNC", True),
    ("MOV R0, #1\nSUB R0, #2", "JNC", False),
    ("MOV R0, #1\nSUB R0, #2", "JN", True),     # result -1
    ("MOV R0, #2\nSUB R0, #1", "JN", False),
    ("NOP", "JMP", True),
]


@pytest.mark.parametrize("setup, branch, taken", CASES)
def test_branch_taken_or_not(setup, branch, taken):
    cpu = run_asm(f"""
        {setup}
        {branch} yes
        MOV R7, #1      ; fall-through marker
        HALT
    yes:
        MOV R7, #2
        HALT
    """)
    assert r(cpu, 7) == (2 if taken else 1)


def test_branches_do_not_change_flags():
    cpu = run_asm("MOV R0, #1\nSUB R0, #2\nJC next\nnext: JN done\ndone: HALT")
    assert cpu.regs.flags == 0b0110  # C and N still set


def test_not_taken_branch_trace_explains_decision():
    cpu = run_asm("MOV R0, #1\nJZ nowhere\nHALT\nnowhere: HALT")
    labels = [e.label for e in cpu.history[1].events]
    assert "Z=0 -> branch not taken" in labels


def test_counting_loop():
    cpu = run_asm("""
        MOV R0, #0
        MOV R1, #100
    loop:
        INC R0
        DEC R1
        JNZ loop
        HALT
    """)
    assert r(cpu, 0) == 100 and cpu.steps == 2 + 300 + 1


def test_unsigned_compare_with_jc_jz():
    """max(a, b) for unsigned values using CMP + JC."""
    cpu = run_asm("""
        MOV R1, #40000
        MOV R2, #12
        CMP R1, R2
        JC  b_bigger
        MOV R0, R1
        HALT
    b_bigger:
        MOV R0, R2
        HALT
    """)
    assert r(cpu, 0) == 40000


@pytest.mark.parametrize("a, b, less", [(-5, 3, True), (3, -5, False), (-32768, 32767, True),
                                         (32767, -32768, False), (4, 4, False), (-1, 0, True)])
def test_signed_less_than_via_n_xor_v(a, b, less):
    """Signed a < b  <=>  N != V after CMP a, b. Built from JN and a V check (V masked from FLAGS is
    not directly testable, so the program uses XOR of the sign bits instead, as real code would)."""
    cpu = run_asm(f"""
        MOV R1, #{a}
        MOV R2, #{b}
        MOV R3, R1
        XOR R3, R2        ; sign bits differ?
        JN  diff_sign
        CMP R1, R2        ; same sign: no overflow possible, N alone decides
        JN  is_less
        JMP not_less
    diff_sign:
        MOV R3, R1
        AND R3, #0x8000   ; a negative (and b not) -> a < b
        JNZ is_less
    not_less:
        MOV R0, #0
        HALT
    is_less:
        MOV R0, #1
        HALT
    """)
    assert r(cpu, 0) == int(less)


def test_infinite_loop_stops_at_step_limit():
    cpu = run_asm("spin: JMP spin", max_steps=50)
    assert cpu.status is CPUStatus.READY and cpu.steps == 50
