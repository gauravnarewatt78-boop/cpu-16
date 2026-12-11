"""Memory operations, addressing modes, memory boundaries and the stack."""

import pytest
from helpers import load_asm, r, run_asm

from cpu16 import CPU, CPUStatus, FaultCode, MachineConfig, StopReason
from cpu16.memory import Memory


# -- addressing modes -------------------------------------------------------- #
def test_load_store_direct():
    cpu = run_asm("LOAD R1, [a]\nADD R1, #1\nSTORE [b], R1\nHALT\na: .word 41\nb: .word 0")
    assert cpu.memory.read(8) == 42  # b: LOAD(2) + ADD(2) + STORE(2) + HALT(1) + a(1)


def test_load_store_register_indirect():
    cpu = run_asm("MOV R2, #0x200\nMOV R1, #99\nSTORE [R2], R1\nLOAD R3, [R2]\nHALT")
    assert cpu.memory.read(0x200) == 99 and r(cpu, 3) == 99


def test_indexed_addressing_with_positive_and_negative_offsets():
    cpu = run_asm("""
        MOV R2, #arr
        LOAD R1, [R2+2]
        MOV R3, #arr+3
        LOAD R4, [R3-3]
        HALT
    arr: .word 10, 20, 30, 40
    """)
    assert r(cpu, 1) == 30 and r(cpu, 4) == 10


def test_indexed_address_wraps_at_16_bits():
    cpu = run_asm("MOV R2, #0xFFFF\nLOAD R1, [R2+0x101]\nHALT\n.org 0x100\n.word 1234")
    assert r(cpu, 1) == 1234


def test_effective_address_calculation_does_not_touch_flags():
    cpu = run_asm("MOV R1, #1\nSUB R1, #1\nMOV R2, #0xFFFF\nLOAD R3, [R2+0x20]\nHALT\n.org 0x1F\n.word 5")
    assert cpu.regs.flags & 1 and r(cpu, 3) == 5


def test_trace_records_memory_reads_and_writes():
    cpu = run_asm("LOAD R1, [0x100]\nMOV R1, #7\nSTORE [0x100], R1\nHALT")
    assert cpu.history[0].mem_reads == [0x100]
    assert cpu.history[2].mem_writes == [(0x100, 0, 7)]
    assert cpu.history[1].mem_reads == []  # instruction fetches are not data reads


# -- memory boundaries ------------------------------------------------------- #
@pytest.mark.parametrize("src", [
    "LOAD R1, [0x100]\nHALT",
    "MOV R2, #0x100\nLOAD R1, [R2]\nHALT",
    "MOV R1, #5\nSTORE [0x0FFF+1], R1\nHALT",
])
def test_access_beyond_memory_faults(src):
    cpu = run_asm(src.replace("0x0FFF+1", "0x100"), memory_size=256, stack_size=16)
    assert cpu.status is CPUStatus.FAULTED and cpu.fault.code is FaultCode.MEMORY_FAULT
    assert cpu.fault.address == 0x100


def test_last_word_of_memory_is_accessible():
    cpu = run_asm("MOV R1, #77\nSTORE [255], R1\nLOAD R2, [255]\nHALT", memory_size=256, stack_size=16)
    assert cpu.status is CPUStatus.HALTED and r(cpu, 2) == 77


def test_faulting_store_leaves_memory_unchanged():
    cpu = run_asm("MOV R1, #1\nSTORE [0x0F00], R1\nMOV R2, #0x1000\nSTORE [R2], R1\nHALT")
    assert cpu.fault.code is FaultCode.MEMORY_FAULT
    assert cpu.memory.read(0x0F00) == 1 and cpu.history[-1].mem_writes == []


def test_jump_outside_memory_faults_on_next_fetch():
    cpu = run_asm("JMP 0x8000", memory_size=4096)
    assert cpu.fault.code is FaultCode.MEMORY_FAULT and cpu.regs.pc == 0x8000


# -- memory views ------------------------------------------------------------ #
def test_memory_view_formats():
    mem = Memory(256)
    mem.write(3, 0xFFFE)
    row = mem.view(3, 1)[0]
    assert row == {"address": 3, "value": 0xFFFE, "hex": "0xFFFE", "dec": 65534, "signed": -2,
                   "bin": "1111 1111 1111 1110"}
    assert len(mem.view(250, 64)) == 6


def test_memory_map():
    cpu = CPU(MachineConfig(memory_size=1024, stack_size=64))
    cpu.load_program([1, 2, 3])
    assert cpu.memory_map() == {"size": 1024, "program": [0, 3], "stack": [960, 1024]}


# -- stack ------------------------------------------------------------------- #
def test_push_pop_is_lifo_and_grows_down():
    cpu = load_asm("MOV R1, #1\nMOV R2, #2\nPUSH R1\nPUSH R2\nPOP R3\nPOP R4\nHALT")
    cpu.run(max_steps=4)
    assert cpu.regs.sp == 4094 and cpu.memory.read(4095) == 1 and cpu.memory.read(4094) == 2
    cpu.run()
    assert (r(cpu, 3), r(cpu, 4)) == (2, 1) and cpu.regs.sp == 4096


def test_pop_on_empty_stack_underflows():
    cpu = run_asm("POP R1\nHALT")
    assert cpu.fault.code is FaultCode.STACK_UNDERFLOW and cpu.regs.sp == 4096 and cpu.regs.pc == 0


def test_stack_overflow_is_detected_at_the_limit():
    cpu = run_asm("loop: PUSH R0\nJMP loop", memory_size=256, stack_size=16)
    assert cpu.fault.code is FaultCode.STACK_OVERFLOW
    assert cpu.regs.sp == 240  # exactly stack_size items were pushed
    assert cpu.memory.read(239) == 0  # the failed push wrote nothing


def test_call_and_ret():
    cpu = run_asm("""
        MOV R1, #5
        CALL double
        CALL double
        HALT
    double:
        ADD R1, R1
        RET
    """)
    assert r(cpu, 1) == 20 and cpu.regs.sp == 4096


def test_call_pushes_address_of_next_instruction():
    cpu = load_asm("CALL subr\nHALT\nsubr: HALT")
    cpu.step()
    assert cpu.memory.read(4095) == 2 and cpu.regs.pc == 3  # CALL is 2 words long


def test_nested_calls_and_saved_registers():
    cpu = run_asm("""
        MOV R1, #1
        CALL outer
        HALT
    outer:
        PUSH R1
        MOV R1, #100
        CALL inner
        POP R1
        RET
    inner:
        ADD R2, R1
        RET
    """)
    assert r(cpu, 1) == 1 and r(cpu, 2) == 100 and cpu.regs.sp == 4096


def test_recursive_factorial():
    cpu = run_asm("""
        MOV R1, #6
        CALL fact
        HALT
    ; R0 <- R1! (recursive)
    fact:
        CMP R1, #1
        JNZ recurse
        MOV R0, #1
        RET
    recurse:
        PUSH R1
        DEC R1
        CALL fact
        POP R1
        MUL R0, R1
        RET
    """)
    assert cpu.status is CPUStatus.HALTED and r(cpu, 0) == 720


def test_ret_with_empty_stack_underflows():
    cpu = run_asm("RET")
    assert cpu.fault.code is FaultCode.STACK_UNDERFLOW


def test_runaway_recursion_overflows_cleanly():
    cpu = run_asm("f: CALL f", memory_size=512, stack_size=32)
    assert cpu.fault.code is FaultCode.STACK_OVERFLOW and cpu.regs.sp == 512 - 32


def test_indirect_jump_through_register():
    cpu = run_asm("MOV R5, #target\nJMP R5\nMOV R1, #1\ntarget: MOV R2, #2\nHALT")
    assert r(cpu, 1) == 0 and r(cpu, 2) == 2


def test_call_through_register():
    cpu = run_asm("MOV R5, #subr\nCALL R5\nHALT\nsubr: MOV R0, #9\nRET")
    assert r(cpu, 0) == 9 and cpu.status is CPUStatus.HALTED


def test_run_result_on_fault():
    cpu = load_asm("POP R0")
    assert cpu.run().reason is StopReason.FAULTED
