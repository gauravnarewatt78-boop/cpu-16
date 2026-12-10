"""CPU-16 instruction set architecture: the single source of truth.

Everything that knows about opcodes, field layout, addressing modes or flags
(decoder, control unit, assembler, documentation, frontend) reads it from here.

Instruction word layout::

     15        10 9     7 6     4 3       0
    +------------+-------+-------+---------+
    |  OPCODE(6) | RD(3) | RS(3) | MODE(4) |   [+ optional 16-bit EXT word]
    +------------+-------+-------+---------+
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum

# --------------------------------------------------------------------------- #
# Word geometry
# --------------------------------------------------------------------------- #
WORD_BITS = 16
WORD_MASK = 0xFFFF
SIGN_BIT = 0x8000
ADDRESS_SPACE = 1 << WORD_BITS  # 65,536 words

NUM_GPRS = 8

OPCODE_SHIFT, OPCODE_MASK = 10, 0x3F
RD_SHIFT = 7
RS_SHIFT = 4
REG_MASK = 0x7
MODE_MASK = 0xF


class Opcode(IntEnum):
    HALT = 0x00
    NOP = 0x01
    MOV = 0x02
    LOAD = 0x03
    STORE = 0x04
    PUSH = 0x05
    POP = 0x06
    ADD = 0x08
    SUB = 0x09
    MUL = 0x0A
    DIV = 0x0B
    INC = 0x0C
    DEC = 0x0D
    CMP = 0x0E
    AND = 0x10
    OR = 0x11
    XOR = 0x12
    NOT = 0x13
    SHL = 0x14
    SHR = 0x15
    JMP = 0x18
    JZ = 0x19
    JNZ = 0x1A
    JC = 0x1B
    JNC = 0x1C
    JN = 0x1D
    CALL = 0x1E
    RET = 0x1F
    OUT = 0x20


class Mode(IntEnum):
    """Addressing modes held in the 4-bit MODE field."""

    REG = 0       # operand is Rs (also "no operand" for forms that use no source)
    IMM = 1       # operand is the EXT word
    DIRECT = 2    # MEM[EXT]
    INDIRECT = 3  # MEM[Rs]
    INDEXED = 4   # MEM[(Rs + EXT) mod 2^16]


MODE_NAMES = {Mode.REG: "register", Mode.IMM: "immediate", Mode.DIRECT: "direct",
              Mode.INDIRECT: "register-indirect", Mode.INDEXED: "indexed"}

#: Modes that are followed by an extension word.
EXT_MODES = frozenset({Mode.IMM, Mode.DIRECT, Mode.INDEXED})
#: Modes that use the RS field.
RS_MODES = frozenset({Mode.REG, Mode.INDIRECT, Mode.INDEXED})
#: Modes that address memory.
MEMORY_MODES = frozenset({Mode.DIRECT, Mode.INDIRECT, Mode.INDEXED})


class Flag(IntEnum):
    """Bit masks within the FLAGS register."""

    Z = 1 << 0  # zero
    C = 1 << 1  # carry / borrow / shifted-out bit
    N = 1 << 2  # negative (bit 15 of result)
    V = 1 << 3  # signed overflow


FLAGS_MASK = Flag.Z | Flag.C | Flag.N | Flag.V


class Form(Enum):
    """Operand shape of an instruction; decides which fields are meaningful."""

    NONE = "none"          # HALT, NOP, RET            -> all fields zero
    REG = "reg"            # INC R1, PUSH R1           -> RD only
    REG_SRC = "reg,src"    # ADD R1, R2 / ADD R1, #5   -> RD + (RS | EXT)
    REG_MEM = "reg,mem"    # LOAD R1, [ea]             -> RD + memory operand
    MEM_REG = "mem,reg"    # STORE [ea], R1            -> memory operand + RD
    TARGET = "target"      # JMP label / JMP R3        -> (RS | EXT), RD zero


FORM_MODES: dict[Form, frozenset[Mode]] = {
    Form.NONE: frozenset({Mode.REG}),
    Form.REG: frozenset({Mode.REG}),
    Form.REG_SRC: frozenset({Mode.REG, Mode.IMM}),
    Form.REG_MEM: MEMORY_MODES,
    Form.MEM_REG: MEMORY_MODES,
    Form.TARGET: frozenset({Mode.REG, Mode.IMM}),
}

#: Forms whose RD field names a register.
FORMS_USING_RD = frozenset({Form.REG, Form.REG_SRC, Form.REG_MEM, Form.MEM_REG})
#: Forms that have a source/target/memory operand (and so may use RS or EXT).
FORMS_WITH_OPERAND = frozenset({Form.REG_SRC, Form.REG_MEM, Form.MEM_REG, Form.TARGET})


@dataclass(frozen=True)
class InstructionSpec:
    opcode: Opcode
    mnemonic: str
    form: Form
    category: str
    flags: str        # flags written by the instruction, e.g. "ZCNV"; "" = none
    summary: str      # one-line plain-English description
    operation: str    # register-transfer notation

    @property
    def modes(self) -> frozenset[Mode]:
        return FORM_MODES[self.form]


def _spec(op: Opcode, form: Form, category: str, flags: str, summary: str, operation: str) -> InstructionSpec:
    return InstructionSpec(op, op.name, form, category, flags, summary, operation)


_ALL = "ZCNV"
SPECS: dict[Opcode, InstructionSpec] = {
    s.opcode: s
    for s in [
        _spec(Opcode.HALT, Form.NONE, "system", "", "Stop the processor.", "halt"),
        _spec(Opcode.NOP, Form.NONE, "system", "", "Do nothing for one instruction.", "-"),
        _spec(Opcode.MOV, Form.REG_SRC, "data", "", "Copy a register or constant into Rd.", "Rd <- src"),
        _spec(Opcode.LOAD, Form.REG_MEM, "data", "", "Read a word from memory into Rd.", "Rd <- MEM[ea]"),
        _spec(Opcode.STORE, Form.MEM_REG, "data", "", "Write Rd to memory.", "MEM[ea] <- Rd"),
        _spec(Opcode.PUSH, Form.REG, "stack", "", "Push Rd onto the stack.", "SP <- SP-1; MEM[SP] <- Rd"),
        _spec(Opcode.POP, Form.REG, "stack", "", "Pop the top of the stack into Rd.", "Rd <- MEM[SP]; SP <- SP+1"),
        _spec(Opcode.ADD, Form.REG_SRC, "arithmetic", _ALL, "Add src to Rd.", "Rd <- Rd + src"),
        _spec(Opcode.SUB, Form.REG_SRC, "arithmetic", _ALL, "Subtract src from Rd.", "Rd <- Rd - src"),
        _spec(Opcode.MUL, Form.REG_SRC, "arithmetic", _ALL, "Multiply Rd by src (unsigned, low 16 bits kept).", "Rd <- (Rd * src)[15:0]"),
        _spec(Opcode.DIV, Form.REG_SRC, "arithmetic", _ALL, "Divide Rd by src (unsigned quotient).", "Rd <- Rd / src"),
        _spec(Opcode.INC, Form.REG, "arithmetic", _ALL, "Add 1 to Rd.", "Rd <- Rd + 1"),
        _spec(Opcode.DEC, Form.REG, "arithmetic", _ALL, "Subtract 1 from Rd.", "Rd <- Rd - 1"),
        _spec(Opcode.CMP, Form.REG_SRC, "arithmetic", _ALL, "Compare Rd with src (subtract, set flags, discard result).", "flags <- Rd - src"),
        _spec(Opcode.AND, Form.REG_SRC, "logic", _ALL, "Bitwise AND src into Rd.", "Rd <- Rd & src"),
        _spec(Opcode.OR, Form.REG_SRC, "logic", _ALL, "Bitwise OR src into Rd.", "Rd <- Rd | src"),
        _spec(Opcode.XOR, Form.REG_SRC, "logic", _ALL, "Bitwise XOR src into Rd.", "Rd <- Rd ^ src"),
        _spec(Opcode.NOT, Form.REG, "logic", _ALL, "Invert every bit of Rd.", "Rd <- ~Rd"),
        _spec(Opcode.SHL, Form.REG_SRC, "logic", _ALL, "Shift Rd left by (src & 15) bits.", "Rd <- Rd << (src & 15)"),
        _spec(Opcode.SHR, Form.REG_SRC, "logic", _ALL, "Shift Rd right (logical) by (src & 15) bits.", "Rd <- Rd >> (src & 15)"),
        _spec(Opcode.JMP, Form.TARGET, "control", "", "Jump to target.", "PC <- target"),
        _spec(Opcode.JZ, Form.TARGET, "control", "", "Jump if the last result was zero (Z=1).", "if Z: PC <- target"),
        _spec(Opcode.JNZ, Form.TARGET, "control", "", "Jump if the last result was not zero (Z=0).", "if !Z: PC <- target"),
        _spec(Opcode.JC, Form.TARGET, "control", "", "Jump if carry/borrow is set (C=1).", "if C: PC <- target"),
        _spec(Opcode.JNC, Form.TARGET, "control", "", "Jump if carry/borrow is clear (C=0).", "if !C: PC <- target"),
        _spec(Opcode.JN, Form.TARGET, "control", "", "Jump if the last result was negative (N=1).", "if N: PC <- target"),
        _spec(Opcode.CALL, Form.TARGET, "control", "", "Call a subroutine: push the return address, then jump.", "SP <- SP-1; MEM[SP] <- PC; PC <- target"),
        _spec(Opcode.RET, Form.NONE, "control", "", "Return from a subroutine: pop the return address into PC.", "PC <- MEM[SP]; SP <- SP+1"),
        _spec(Opcode.OUT, Form.REG, "system", "", "Write Rd to the output console.", "console <- Rd"),
    ]
}

BY_MNEMONIC: dict[str, InstructionSpec] = {s.mnemonic: s for s in SPECS.values()}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def encode_word(opcode: int, rd: int = 0, rs: int = 0, mode: int = 0) -> int:
    """Pack fields into a 16-bit instruction word (fields are range-checked)."""
    for name, value, mask in (("opcode", opcode, OPCODE_MASK), ("rd", rd, REG_MASK),
                              ("rs", rs, REG_MASK), ("mode", mode, MODE_MASK)):
        if not 0 <= value <= mask:
            raise ValueError(f"{name} {value} out of range 0..{mask}")
    return (opcode << OPCODE_SHIFT) | (rd << RD_SHIFT) | (rs << RS_SHIFT) | mode


def split_word(word: int) -> tuple[int, int, int, int]:
    """Unpack a 16-bit word into (opcode, rd, rs, mode)."""
    word &= WORD_MASK
    return ((word >> OPCODE_SHIFT) & OPCODE_MASK, (word >> RD_SHIFT) & REG_MASK,
            (word >> RS_SHIFT) & REG_MASK, word & MODE_MASK)


def to_signed(value: int) -> int:
    """Interpret a 16-bit word as two's-complement."""
    value &= WORD_MASK
    return value - ADDRESS_SPACE if value & SIGN_BIT else value


def to_word(value: int) -> int:
    """Wrap any integer to 16 bits (accepts negative numbers)."""
    return value & WORD_MASK


def instruction_length(mode: int) -> int:
    """Number of words an instruction with this MODE occupies."""
    return 2 if mode in EXT_MODES else 1
