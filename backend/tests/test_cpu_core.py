"""Stage 2: control-unit sequencing, run loop, breakpoints and precise faults."""

import pytest

from cpu16 import CPU, CPUStatus, EmulatorError, FaultCode, MachineConfig, StopReason
from cpu16.isa import Opcode, encode_word
from cpu16.trace import Stage

NOP = encode_word(Opcode.NOP)
HALT = encode_word(Opcode.HALT)


def small_cpu(**kw) -> CPU:
    return CPU(MachineConfig(memory_size=256, stack_size=32, **kw))


# -- configuration ---------------------------------------------------------- #
@pytest.mark.parametrize("kw", [
    {"memory_size": 255}, {"memory_size": 65537},
    {"memory_size": 256, "stack_size": 8}, {"memory_size": 256, "stack_size": 129},
])
def test_invalid_config_rejected(kw):
    with pytest.raises(EmulatorError):
        MachineConfig(**kw)


def test_max_memory_config_allowed():
    cpu = CPU(MachineConfig(memory_size=65536))
    assert cpu.regs.sp == 65536


# -- reset ------------------------------------------------------------------ #
def test_reset_state():
    cpu = small_cpu()
    assert cpu.status is CPUStatus.READY
    assert all(cpu.regs.read(i) == 0 for i in range(8))
    assert cpu.regs.pc == 0 and cpu.regs.flags == 0 and cpu.regs.sp == 256
    assert cpu.steps == 0 and cpu.cycles == 0


def test_reset_keeps_memory_unless_asked():
    cpu = small_cpu()
    cpu.load_program([NOP, NOP, HALT])
    cpu.run()
    cpu.reset()
    assert cpu.memory.dump(0, 3) == [NOP, NOP, HALT] and cpu.regs.pc == 0
    cpu.reset(clear_memory=True)
    assert cpu.memory.dump(0, 3) == [0, 0, 0]


def test_load_program_that_does_not_fit_is_rejected():
    cpu = small_cpu()
    with pytest.raises(EmulatorError):
        cpu.load_program([NOP] * 10, origin=250)
    with pytest.raises(EmulatorError):
        cpu.load_program([0x1_0000])


# -- fetch / halt ----------------------------------------------------------- #
def test_halt():
    cpu = small_cpu()
    cpu.load_program([HALT])
    rec = cpu.step()
    assert cpu.status is CPUStatus.HALTED and rec.halted
    assert cpu.regs.pc == 1 and cpu.regs.get("IR") == HALT
    assert rec.cycles == 1 and rec.words == [HALT]


def test_fetch_emits_bus_events_in_order():
    cpu = small_cpu()
    cpu.load_program([NOP])
    rec = cpu.step()
    labels = [e.label for e in rec.events if e.stage is Stage.FETCH]
    assert labels == ["MAR <- PC", "address bus <- 0x0000", "MDR <- MEM[0x0000]", "IR <- MDR", "PC <- PC + 1"]
    assert rec.events[-1].stage is Stage.EXECUTE


def test_cleared_memory_halts():
    cpu = small_cpu()
    result = cpu.run()
    assert result.reason is StopReason.HALTED and result.steps == 1


def test_step_after_halt_does_nothing():
    cpu = small_cpu()
    cpu.load_program([HALT])
    cpu.step()
    assert cpu.step() is None and cpu.steps == 1


def test_reg_changes_recorded():
    cpu = small_cpu()
    cpu.load_program([NOP])
    rec = cpu.step()
    assert rec.reg_changes == {"PC": (0, 1), "IR": (0, NOP)}


# -- run loop --------------------------------------------------------------- #
def test_run_to_halt():
    cpu = small_cpu()
    cpu.load_program([NOP, NOP, HALT])
    result = cpu.run()
    assert result.reason is StopReason.HALTED and result.steps == 3
    assert cpu.cycles == 3 and len(cpu.history) == 3


def test_breakpoint_stops_before_instruction_and_resumes():
    cpu = small_cpu()
    cpu.load_program([NOP] * 5 + [HALT])
    result = cpu.run(breakpoints={3})
    assert result.reason is StopReason.BREAKPOINT and cpu.regs.pc == 3 and result.steps == 3
    result = cpu.run(breakpoints={3})
    assert result.reason is StopReason.HALTED and cpu.regs.pc == 6


def test_breakpoint_on_batch_boundary_stops_when_not_resuming():
    cpu = small_cpu()
    cpu.load_program([NOP] * 5 + [HALT])
    assert cpu.run(max_steps=3, breakpoints={3}).reason is StopReason.STEP_LIMIT  # now at PC=3
    result = cpu.run(breakpoints={3}, resume=False)
    assert result.reason is StopReason.BREAKPOINT and result.steps == 0 and cpu.regs.pc == 3


def test_step_limit():
    cpu = small_cpu()
    cpu.load_program([NOP] * 100)
    result = cpu.run(max_steps=10)
    assert result.reason is StopReason.STEP_LIMIT and cpu.regs.pc == 10


def test_history_limit():
    cpu = small_cpu(history_limit=4)
    cpu.load_program([NOP] * 10 + [HALT])
    cpu.run()
    assert len(cpu.history) == 4 and cpu.history[-1].halted


# -- precise faults ---------------------------------------------------------- #
def test_running_off_the_end_of_memory_faults_on_fetch():
    cpu = small_cpu()
    cpu.load_program([NOP] * 256)
    result = cpu.run()
    assert result.reason is StopReason.FAULTED
    assert cpu.fault.code is FaultCode.MEMORY_FAULT and cpu.fault.address == 256
    assert cpu.regs.pc == 256  # PC still points at the faulting fetch


def test_undefined_opcode_faults_precisely():
    cpu = small_cpu()
    bad = encode_word(0x3F)
    cpu.load_program([NOP, bad, HALT])
    cpu.step()
    before = cpu.regs.snapshot()
    rec = cpu.step()
    assert cpu.status is CPUStatus.FAULTED
    assert rec.fault["code"] == "ILLEGAL_INSTRUCTION"
    after = cpu.regs.snapshot()
    assert after["PC"] == 1 == before["PC"]
    assert {k: v for k, v in after.items() if k != "IR"} == {k: v for k, v in before.items() if k != "IR"}
    assert after["IR"] == bad  # IR shows the culprit
    assert cpu.step() is None


def test_reserved_addressing_mode_faults():
    cpu = small_cpu()
    cpu.load_program([encode_word(Opcode.NOP, 0, 0, 7)])
    cpu.step()
    assert cpu.fault.code is FaultCode.ILLEGAL_INSTRUCTION and "addressing mode" in cpu.fault.message


def test_extension_word_fetched_past_end_of_memory_faults():
    cpu = small_cpu()
    cpu.load_program([encode_word(Opcode.MOV, 0, 0, 1)], origin=255)
    cpu.reset(entry=255)
    cpu.step()
    assert cpu.fault.code is FaultCode.MEMORY_FAULT and cpu.regs.pc == 255
