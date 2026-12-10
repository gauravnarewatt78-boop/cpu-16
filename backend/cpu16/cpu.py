"""The CPU-16 control unit: sequences FETCH -> DECODE -> EXECUTE -> MEMORY -> WRITEBACK.

Precise exceptions
------------------
Each instruction runs inside a :class:`_Transaction`. Architectural writes
(registers, PC, SP, FLAGS, memory, console output) are *staged* in the
transaction and applied in one go at the end. If any stage raises a
:class:`CPUFault`, the staged writes are thrown away, so a faulting
instruction leaves the machine exactly as it found it, with PC still
pointing at the faulting instruction.

Only the debugging latches (IR, MAR, MDR, EXT) are updated live, so the user
can see which instruction faulted.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum

from . import alu
from .alu import ALUOp
from .decoder import decode_word, disassemble_at, format_instruction
from .faults import CPUFault, EmulatorError, FaultCode
from .isa import ADDRESS_SPACE, EXT_MODES, WORD_MASK, Flag, InstructionSpec, Mode, Opcode
from .memory import Memory
from .registers import GPR_NAMES, RegisterFile
from .trace import Bus, BusEvent, Stage, StepRecord, Unit

E, M, W = Stage.EXECUTE, Stage.MEMORY, Stage.WRITEBACK


class CPUStatus(str, Enum):
    READY = "READY"      # can execute the next instruction
    HALTED = "HALTED"    # executed HALT
    FAULTED = "FAULTED"  # stopped by a CPU fault


class StopReason(str, Enum):
    HALTED = "HALTED"
    FAULTED = "FAULTED"
    BREAKPOINT = "BREAKPOINT"
    STEP_LIMIT = "STEP_LIMIT"


@dataclass(frozen=True)
class MachineConfig:
    memory_size: int = 4096
    stack_size: int = 256
    history_limit: int = 10_000

    MIN_MEMORY = 256
    MIN_STACK = 16

    def __post_init__(self) -> None:
        if not self.MIN_MEMORY <= self.memory_size <= ADDRESS_SPACE:
            raise EmulatorError(f"memory_size must be {self.MIN_MEMORY}..{ADDRESS_SPACE} words, got {self.memory_size}")
        if not self.MIN_STACK <= self.stack_size <= self.memory_size // 2:
            raise EmulatorError(
                f"stack_size must be {self.MIN_STACK}..{self.memory_size // 2} words, got {self.stack_size}"
            )
        if self.history_limit < 0:
            raise EmulatorError("history_limit must be >= 0")

    @property
    def stack_limit(self) -> int:
        """Lowest address the stack may occupy."""
        return self.memory_size - self.stack_size


@dataclass(frozen=True)
class DecodedInstruction:
    opcode: Opcode
    spec: InstructionSpec
    rd: int
    rs: int
    mode: Mode
    ext: int | None
    address: int  # where the instruction word lives

    @property
    def text(self) -> str:
        return format_instruction(self.spec, self.mode, self.rd, self.rs, self.ext)


@dataclass
class RunResult:
    steps: int
    reason: StopReason
    last: StepRecord | None


class _Transaction:
    """Staged state changes for one instruction (see module docstring)."""

    def __init__(self, cpu: "CPU", record: StepRecord) -> None:
        self.cpu = cpu
        self.record = record
        self.pc = cpu.regs.pc
        self.regs: dict[str, int] = {}
        self.mem: dict[int, int] = {}
        self.output: list[int] = []
        self.halt = False

    # -- tracing ------------------------------------------------------------ #
    def event(self, stage: Stage, source: Unit, dest: Unit, bus: Bus, value: int | None, label: str) -> None:
        self.record.events.append(BusEvent(stage, source, dest, bus, value, label))

    # -- register access ---------------------------------------------------- #
    def get_reg(self, name: str) -> int:
        return self.regs.get(name, self.cpu.regs.get(name))

    def gpr(self, index: int) -> int:
        return self.get_reg(GPR_NAMES[index])

    def set_reg(self, name: str, value: int, source: Unit = Unit.ALU) -> None:
        value &= 0x1FFFF if name == "SP" else WORD_MASK
        self.regs[name] = value
        dest = Unit.REGFILE if name in GPR_NAMES else Unit[name]
        self.event(W, source, dest, Bus.INTERNAL, value, f"{name} <- 0x{value:04X}")

    def set_pc(self, value: int, source: Unit = Unit.CONTROL) -> None:
        self.pc = value & WORD_MASK
        self.event(W, source, Unit.PC, Bus.CONTROL, self.pc, f"PC <- 0x{self.pc:04X}")

    # -- memory access (through MAR/MDR) ------------------------------------ #
    def mem_read(self, address: int, stage: Stage, action: str = "read") -> int:
        internal = self.cpu.regs.internal
        internal["MAR"] = address & WORD_MASK
        self.event(stage, Unit.MAR, Unit.MEMORY, Bus.ADDRESS, address & WORD_MASK, f"address bus <- 0x{address & WORD_MASK:04X}")
        value = self.mem[address] if address in self.mem else self.cpu.memory.read(address, action)
        internal["MDR"] = value
        self.event(stage, Unit.MEMORY, Unit.MDR, Bus.DATA, value, f"MDR <- MEM[0x{address:04X}]")
        self.record.cycles += 1
        if stage is M:
            self.record.mem_reads.append(address)
        return value

    def mem_write(self, address: int, value: int) -> None:
        self.cpu.memory.read(address, "write")  # bounds check now so the fault is precise
        value &= WORD_MASK
        internal = self.cpu.regs.internal
        internal["MAR"], internal["MDR"] = address & WORD_MASK, value
        self.event(M, Unit.MAR, Unit.MEMORY, Bus.ADDRESS, address, f"address bus <- 0x{address:04X}")
        self.event(M, Unit.MDR, Unit.MEMORY, Bus.DATA, value, f"MEM[0x{address:04X}] <- MDR (0x{value:04X})")
        self.mem[address] = value
        self.record.cycles += 1


Handler = Callable[[DecodedInstruction, _Transaction], None]

_BINARY_ALU = {Opcode.ADD: ALUOp.ADD, Opcode.SUB: ALUOp.SUB, Opcode.MUL: ALUOp.MUL, Opcode.DIV: ALUOp.DIV,
               Opcode.AND: ALUOp.AND, Opcode.OR: ALUOp.OR, Opcode.XOR: ALUOp.XOR,
               Opcode.SHL: ALUOp.SHL, Opcode.SHR: ALUOp.SHR}
#: Branch conditions: (flag, required state); None = unconditional.
_BRANCHES: dict[Opcode, tuple[Flag, bool] | None] = {
    Opcode.JMP: None, Opcode.JZ: (Flag.Z, True), Opcode.JNZ: (Flag.Z, False),
    Opcode.JC: (Flag.C, True), Opcode.JNC: (Flag.C, False), Opcode.JN: (Flag.N, True),
}


class CPU:
    def __init__(self, config: MachineConfig | None = None) -> None:
        self.config = config or MachineConfig()
        self.memory = Memory(self.config.memory_size)
        self.regs = RegisterFile()
        self.history: deque[StepRecord] = deque(maxlen=self.config.history_limit or None)
        self.output: list[int] = []
        self.program_range: tuple[int, int] = (0, 0)  # [start, end) of the loaded image
        self._handlers = self._build_handlers()
        self.reset()

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    def reset(self, *, clear_memory: bool = False, entry: int = 0) -> None:
        """Reset registers and status; memory is kept unless clear_memory."""
        if clear_memory:
            self.memory.clear()
            self.program_range = (0, 0)
        self.regs.reset(sp=self.config.memory_size, pc=entry)
        self.status = CPUStatus.READY
        self.fault: CPUFault | None = None
        self.steps = 0
        self.cycles = 0
        self.history.clear()
        self.output.clear()

    def load_program(self, words: Iterable[int], origin: int = 0, entry: int = 0) -> None:
        """Clear memory, copy the program in at origin, and reset with PC = entry."""
        words = list(words)
        self.memory.clear()
        self.memory.load(words, origin)
        self.program_range = (origin, origin + len(words))
        self.reset(entry=entry)

    @property
    def can_step(self) -> bool:
        return self.status is CPUStatus.READY

    def memory_map(self) -> dict:
        return {
            "size": self.config.memory_size,
            "program": list(self.program_range),
            "stack": [self.config.stack_limit, self.config.memory_size],
        }

    def disassemble(self, address: int) -> tuple[str, int]:
        return disassemble_at(self.memory.read, address)

    # ------------------------------------------------------------------ #
    # Execution
    # ------------------------------------------------------------------ #
    def step(self) -> StepRecord | None:
        """Execute one instruction. Returns None if the CPU is halted or faulted."""
        if not self.can_step:
            return None
        before = self.regs.snapshot()
        record = StepRecord(index=self.steps, pc=self.regs.pc, words=[], internal_before=dict(self.regs.internal))
        txn = _Transaction(self, record)
        try:
            decoded = self._fetch_and_decode(txn)
            record.text, record.mnemonic = decoded.text, decoded.spec.mnemonic
            self._handlers[decoded.opcode](decoded, txn)
            self._commit(txn)
        except CPUFault as fault:
            self.status = CPUStatus.FAULTED
            self.fault = fault
            record.fault = fault.to_dict()
        after = self.regs.snapshot()
        record.reg_changes = {k: (before[k], after[k]) for k in after if before[k] != after[k]}
        self.steps += 1
        self.cycles += record.cycles
        self.history.append(record)
        return record

    def step_back(self) -> StepRecord | None:
        """Undo the most recent instruction exactly (registers, latches, memory,
        console output, counters and status). Returns the undone record, or
        None when there is no history left to undo."""
        if not self.history:
            return None
        rec = self.history.pop()
        for address, old, _new in reversed(rec.mem_writes):
            self.memory.write(address, old)
        for name, (old, _new) in rec.reg_changes.items():
            self.regs.set(name, old)
        self.regs.internal.clear()
        self.regs.internal.update(rec.internal_before)
        if rec.output:
            del self.output[-len(rec.output):]
        self.steps -= 1
        self.cycles -= rec.cycles
        self.status = CPUStatus.READY
        self.fault = None
        return rec

    def run(self, max_steps: int = 100_000, breakpoints: Iterable[int] = (), resume: bool = True) -> RunResult:
        """Run until HALT, a fault, a breakpoint, or max_steps instructions.

        A breakpoint stops the CPU *before* the instruction at that address
        executes. With resume=True (the default) the instruction the run
        starts on is not treated as a breakpoint, so calling run() again
        continues past the breakpoint it stopped at. A caller that splits
        one long run into batches passes resume=False for the later batches,
        so a breakpoint that falls exactly on a batch boundary still stops.
        """
        bps = set(breakpoints)
        steps, last = 0, None
        while True:
            if self.status is CPUStatus.HALTED:
                return RunResult(steps, StopReason.HALTED, last)
            if self.status is CPUStatus.FAULTED:
                return RunResult(steps, StopReason.FAULTED, last)
            if steps >= max_steps:
                return RunResult(steps, StopReason.STEP_LIMIT, last)
            if (steps > 0 or not resume) and self.regs.pc in bps:
                return RunResult(steps, StopReason.BREAKPOINT, last)
            last = self.step()
            steps += 1

    # ------------------------------------------------------------------ #
    # FETCH / DECODE / WRITEBACK
    # ------------------------------------------------------------------ #
    def _fetch_and_decode(self, t: _Transaction) -> DecodedInstruction:
        address = t.pc
        # FETCH
        t.event(Stage.FETCH, Unit.PC, Unit.MAR, Bus.INTERNAL, address, "MAR <- PC")
        word = t.mem_read(address, Stage.FETCH, "instruction fetch")
        self.regs.set("IR", word)
        t.event(Stage.FETCH, Unit.MDR, Unit.IR, Bus.INTERNAL, word, "IR <- MDR")
        t.pc = (t.pc + 1) & WORD_MASK
        t.event(Stage.FETCH, Unit.CONTROL, Unit.PC, Bus.CONTROL, t.pc, "PC <- PC + 1")
        t.record.words.append(word)

        # DECODE (validated before the EXT word is fetched)
        t.event(Stage.DECODE, Unit.IR, Unit.DECODER, Bus.INTERNAL, word, f"decode 0x{word:04X}")
        spec, mode, rd, rs = decode_word(word, address)
        t.event(Stage.DECODE, Unit.DECODER, Unit.CONTROL, Bus.CONTROL, None,
                f"{spec.mnemonic}: rd=R{rd} rs=R{rs} mode={mode.name}")
        ext = None
        if mode in EXT_MODES:
            t.event(Stage.DECODE, Unit.PC, Unit.MAR, Bus.INTERNAL, t.pc, "MAR <- PC")
            ext = t.mem_read(t.pc, Stage.DECODE, "operand fetch")
            self.regs.internal["EXT"] = ext
            t.event(Stage.DECODE, Unit.MDR, Unit.EXT, Bus.INTERNAL, ext, "EXT <- MDR")
            t.pc = (t.pc + 1) & WORD_MASK
            t.event(Stage.DECODE, Unit.CONTROL, Unit.PC, Bus.CONTROL, t.pc, "PC <- PC + 1")
            t.record.words.append(ext)
        return DecodedInstruction(spec.opcode, spec, rd, rs, mode, ext, address)

    def _commit(self, t: _Transaction) -> None:
        """WRITEBACK: apply every staged change at once."""
        for address, value in t.mem.items():
            old = self.memory.read(address)
            self.memory.write(address, value)
            t.record.mem_writes.append((address, old, value))
        for name, value in t.regs.items():
            self.regs.set(name, value)
        self.regs.pc = t.pc
        self.output.extend(t.output)
        t.record.output = list(t.output)
        if t.halt:
            self.status = CPUStatus.HALTED
            t.record.halted = True

    # ------------------------------------------------------------------ #
    # Operand helpers
    # ------------------------------------------------------------------ #
    def _source(self, d: DecodedInstruction, t: _Transaction, dest: Unit, port: str) -> int:
        """Read the register-or-immediate source operand onto an internal bus."""
        if d.mode is Mode.REG:
            value = t.gpr(d.rs)
            t.event(E, Unit.REGFILE, dest, Bus.INTERNAL, value, f"{port} <- R{d.rs} (0x{value:04X})")
        else:
            value = d.ext
            t.event(E, Unit.EXT, dest, Bus.INTERNAL, value, f"{port} <- EXT (0x{value:04X})")
        return value

    def _effective_address(self, d: DecodedInstruction, t: _Transaction) -> int:
        if d.mode is Mode.DIRECT:
            ea = d.ext
            t.event(E, Unit.EXT, Unit.MAR, Bus.INTERNAL, ea, f"EA <- EXT (0x{ea:04X})")
        elif d.mode is Mode.INDIRECT:
            ea = t.gpr(d.rs)
            t.event(E, Unit.REGFILE, Unit.MAR, Bus.INTERNAL, ea, f"EA <- R{d.rs} (0x{ea:04X})")
        else:  # INDEXED: address adder in the ALU, flags untouched
            base = t.gpr(d.rs)
            ea = (base + d.ext) & WORD_MASK
            t.event(E, Unit.REGFILE, Unit.ALU, Bus.INTERNAL, base, f"ALU.A <- R{d.rs} (0x{base:04X})")
            t.event(E, Unit.EXT, Unit.ALU, Bus.INTERNAL, d.ext, f"ALU.B <- EXT (0x{d.ext:04X})")
            t.event(E, Unit.ALU, Unit.MAR, Bus.INTERNAL, ea, f"EA <- R{d.rs} + EXT = 0x{ea:04X}")
        return ea

    def _push(self, t: _Transaction, value: int, what: str) -> None:
        sp = t.get_reg("SP")
        if sp <= self.config.stack_limit:
            raise CPUFault(FaultCode.STACK_OVERFLOW,
                           f"cannot push {what}: stack is full (SP=0x{sp:04X}, limit 0x{self.config.stack_limit:04X})",
                           sp - 1)
        new_sp = sp - 1
        t.event(E, Unit.SP, Unit.ALU, Bus.INTERNAL, new_sp, f"SP - 1 = 0x{new_sp:04X}")
        t.mem_write(new_sp, value)
        t.set_reg("SP", new_sp, Unit.ALU)

    def _pop(self, t: _Transaction, what: str) -> int:
        sp = t.get_reg("SP")
        if sp >= self.config.memory_size:
            raise CPUFault(FaultCode.STACK_UNDERFLOW, f"cannot pop {what}: stack is empty (SP=0x{sp:04X})", sp)
        t.event(E, Unit.SP, Unit.MAR, Bus.INTERNAL, sp, f"EA <- SP (0x{sp:04X})")
        value = t.mem_read(sp, M)
        t.set_reg("SP", sp + 1, Unit.ALU)
        return value

    # ------------------------------------------------------------------ #
    # Instruction handlers
    # ------------------------------------------------------------------ #
    def _build_handlers(self) -> dict[Opcode, Handler]:
        h: dict[Opcode, Handler] = {
            Opcode.HALT: self._op_halt, Opcode.NOP: self._op_nop,
            Opcode.MOV: self._op_mov, Opcode.LOAD: self._op_load, Opcode.STORE: self._op_store,
            Opcode.PUSH: self._op_push, Opcode.POP: self._op_pop,
            Opcode.INC: lambda d, t: self._alu(d, t, ALUOp.ADD, constant=1),
            Opcode.DEC: lambda d, t: self._alu(d, t, ALUOp.SUB, constant=1),
            Opcode.NOT: lambda d, t: self._alu(d, t, ALUOp.NOT, constant=0),
            Opcode.CMP: lambda d, t: self._alu(d, t, ALUOp.SUB, write=False),
            Opcode.CALL: self._op_call, Opcode.RET: self._op_ret, Opcode.OUT: self._op_out,
        }
        for opcode, op in _BINARY_ALU.items():
            h[opcode] = lambda d, t, op=op: self._alu(d, t, op)
        for opcode in _BRANCHES:
            h[opcode] = self._op_branch
        missing = set(Opcode) - set(h)
        assert not missing, f"no handler for {missing}"
        return h

    def _alu(self, d: DecodedInstruction, t: _Transaction, op: ALUOp,
             constant: int | None = None, write: bool = True) -> None:
        a = t.gpr(d.rd)
        t.event(E, Unit.REGFILE, Unit.ALU, Bus.INTERNAL, a, f"ALU.A <- R{d.rd} (0x{a:04X})")
        if constant is None:
            b = self._source(d, t, Unit.ALU, "ALU.B")
        else:
            b = constant
            if op is not ALUOp.NOT:
                t.event(E, Unit.CONTROL, Unit.ALU, Bus.INTERNAL, b, f"ALU.B <- {b}")
        res = alu.execute(op, a, b)
        expr = f"~0x{a:04X}" if op is ALUOp.NOT else f"0x{a:04X} {alu.SYMBOLS[op]} 0x{b:04X}"
        t.event(E, Unit.ALU, Unit.ALU, Bus.INTERNAL, res.value, f"ALU: {expr} = 0x{res.value:04X}")
        if write:
            t.set_reg(GPR_NAMES[d.rd], res.value, Unit.ALU)
        t.set_reg("FLAGS", res.flags, Unit.ALU)

    def _op_halt(self, d: DecodedInstruction, t: _Transaction) -> None:
        t.event(E, Unit.CONTROL, Unit.CONTROL, Bus.CONTROL, None, "HALT: stop the clock")
        t.halt = True

    def _op_nop(self, d: DecodedInstruction, t: _Transaction) -> None:
        t.event(E, Unit.CONTROL, Unit.CONTROL, Bus.CONTROL, None, "NOP: no operation")

    def _op_mov(self, d: DecodedInstruction, t: _Transaction) -> None:
        value = self._source(d, t, Unit.REGFILE, f"R{d.rd}")
        t.set_reg(GPR_NAMES[d.rd], value, Unit.EXT if d.mode is Mode.IMM else Unit.REGFILE)

    def _op_load(self, d: DecodedInstruction, t: _Transaction) -> None:
        ea = self._effective_address(d, t)
        value = t.mem_read(ea, M, "read")
        t.set_reg(GPR_NAMES[d.rd], value, Unit.MDR)

    def _op_store(self, d: DecodedInstruction, t: _Transaction) -> None:
        ea = self._effective_address(d, t)
        value = t.gpr(d.rd)
        t.event(E, Unit.REGFILE, Unit.MDR, Bus.INTERNAL, value, f"MDR <- R{d.rd} (0x{value:04X})")
        t.mem_write(ea, value)

    def _op_push(self, d: DecodedInstruction, t: _Transaction) -> None:
        value = t.gpr(d.rd)
        t.event(E, Unit.REGFILE, Unit.MDR, Bus.INTERNAL, value, f"MDR <- R{d.rd} (0x{value:04X})")
        self._push(t, value, f"R{d.rd}")

    def _op_pop(self, d: DecodedInstruction, t: _Transaction) -> None:
        t.set_reg(GPR_NAMES[d.rd], self._pop(t, f"into R{d.rd}"), Unit.MDR)

    def _target(self, d: DecodedInstruction, t: _Transaction) -> int:
        return self._source(d, t, Unit.CONTROL, "target")

    def _op_branch(self, d: DecodedInstruction, t: _Transaction) -> None:
        cond = _BRANCHES[d.opcode]
        target = self._target(d, t)
        flags = t.get_reg("FLAGS")
        if cond is None:
            taken = True
        else:
            flag, want = cond
            taken = bool(flags & flag) == want
            t.event(E, Unit.FLAGS, Unit.CONTROL, Bus.CONTROL, flags,
                    f"{flag.name}={int(bool(flags & flag))} -> branch {'taken' if taken else 'not taken'}")
        if taken:
            t.set_pc(target)

    def _op_call(self, d: DecodedInstruction, t: _Transaction) -> None:
        target = self._target(d, t)
        t.event(E, Unit.PC, Unit.MDR, Bus.INTERNAL, t.pc, f"MDR <- return address 0x{t.pc:04X}")
        self._push(t, t.pc, "return address")
        t.set_pc(target)

    def _op_ret(self, d: DecodedInstruction, t: _Transaction) -> None:
        t.set_pc(self._pop(t, "return address"), Unit.MDR)

    def _op_out(self, d: DecodedInstruction, t: _Transaction) -> None:
        value = t.gpr(d.rd)
        t.event(E, Unit.REGFILE, Unit.CONSOLE, Bus.DATA, value, f"console <- R{d.rd} ({value})")
        t.output.append(value)
