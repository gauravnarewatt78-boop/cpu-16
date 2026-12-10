"""Instruction decoder and disassembler (pure functions, no CPU state).

Decoding is *strict*: besides undefined opcodes and reserved modes, a mode
the instruction does not accept, or a non-zero value in a field the
instruction does not use, is an ILLEGAL_INSTRUCTION. That catches execution
running into data instead of silently doing something odd.
"""

from __future__ import annotations

from collections.abc import Callable

from .faults import CPUFault, FaultCode
from .isa import (
    FORMS_USING_RD, FORMS_WITH_OPERAND, MODE_NAMES, RS_MODES, SPECS, Form, InstructionSpec, Mode, Opcode,
    instruction_length, split_word, to_signed,
)


def decode_word(word: int, address: int | None = None) -> tuple[InstructionSpec, Mode, int, int]:
    """Validate an instruction word; return (spec, mode, rd, rs) or raise ILLEGAL_INSTRUCTION."""
    op, rd, rs, mode = split_word(word)
    where = f" (word 0x{word:04X}" + (f" at 0x{address:04X})" if address is not None else ")")

    def illegal(msg: str) -> CPUFault:
        return CPUFault(FaultCode.ILLEGAL_INSTRUCTION, msg + where, address)

    try:
        opcode = Opcode(op)
    except ValueError:
        raise illegal(f"undefined opcode 0x{op:02X}") from None
    spec = SPECS[opcode]
    try:
        m = Mode(mode)
    except ValueError:
        raise illegal(f"reserved addressing mode {mode}") from None
    if m not in spec.modes:
        raise illegal(f"{spec.mnemonic} does not accept {MODE_NAMES[m]} addressing")
    if rd and spec.form not in FORMS_USING_RD:
        raise illegal(f"{spec.mnemonic} does not use the RD field, but it is {rd}")
    if rs and not (spec.form in FORMS_WITH_OPERAND and m in RS_MODES):
        raise illegal(f"{spec.mnemonic} does not use the RS field here, but it is {rs}")
    return spec, m, rd, rs


def _imm(v: int) -> str:
    return str(v) if v <= 255 else f"0x{v:04X}"


def _mem(mode: Mode, rs: int, ext: int | None) -> str:
    if mode is Mode.DIRECT:
        return f"[0x{ext:04X}]"
    if mode is Mode.INDIRECT:
        return f"[R{rs}]"
    off = to_signed(ext)
    return f"[R{rs}{'+' if off >= 0 else '-'}{abs(off)}]"


def format_instruction(spec: InstructionSpec, mode: Mode, rd: int, rs: int, ext: int | None) -> str:
    """Assembly text for a decoded instruction, in the assembler's own syntax."""
    if mode in (Mode.IMM, Mode.DIRECT, Mode.INDEXED) and ext is None:
        ext = 0
    src = f"R{rs}" if mode is Mode.REG else f"#{_imm(ext)}" if mode is Mode.IMM else ""
    match spec.form:
        case Form.NONE:
            return spec.mnemonic
        case Form.REG:
            return f"{spec.mnemonic} R{rd}"
        case Form.REG_SRC:
            return f"{spec.mnemonic} R{rd}, {src}"
        case Form.REG_MEM:
            return f"{spec.mnemonic} R{rd}, {_mem(mode, rs, ext)}"
        case Form.MEM_REG:
            return f"{spec.mnemonic} {_mem(mode, rs, ext)}, R{rd}"
        case Form.TARGET:
            return f"{spec.mnemonic} " + (f"R{rs}" if mode is Mode.REG else f"0x{ext:04X}")
    raise AssertionError(spec.form)  # pragma: no cover


def disassemble_at(read: Callable[[int], int], address: int) -> tuple[str, int]:
    """Disassemble the instruction at address. Returns (text, length in words).

    Words that are not legal instructions come back as a `.word` directive.
    """
    word = read(address)
    try:
        spec, mode, rd, rs = decode_word(word, address)
    except CPUFault:
        return f".word 0x{word:04X}", 1
    length = instruction_length(mode)
    ext = None
    if length == 2:
        try:
            ext = read(address + 1)
        except CPUFault:
            return f".word 0x{word:04X}", 1
    return format_instruction(spec, mode, rd, rs, ext), length
