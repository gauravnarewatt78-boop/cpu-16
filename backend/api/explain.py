"""Instruction-monitor descriptions: what the instruction at an address is and,
given the current machine state, exactly what it is about to do."""

from __future__ import annotations

from cpu16 import CPU, CPUFault
from cpu16.decoder import decode_word, format_instruction
from cpu16.isa import MODE_NAMES, WORD_MASK, Flag, InstructionSpec, Mode, Opcode, instruction_length, split_word

_ALU_SYMBOL = {Opcode.ADD: "+", Opcode.SUB: "-", Opcode.MUL: "×", Opcode.DIV: "÷", Opcode.AND: "AND",
               Opcode.OR: "OR", Opcode.XOR: "XOR", Opcode.SHL: "<<", Opcode.SHR: ">>"}
_COND = {Opcode.JZ: (Flag.Z, 1), Opcode.JNZ: (Flag.Z, 0), Opcode.JC: (Flag.C, 1),
         Opcode.JNC: (Flag.C, 0), Opcode.JN: (Flag.N, 1)}


def describe(cpu: CPU, address: int, source_map: dict[int, int]) -> dict:
    base: dict = {"address": address, "line": source_map.get(address)}
    try:
        word = cpu.memory.read(address)
    except CPUFault:
        return {**base, "valid": False, "error": f"address 0x{address:04X} is outside memory"}
    op, rd, rs, mode = split_word(word)
    base.update(word=word, binary=f"{word:016b}", fields={"opcode": op, "rd": rd, "rs": rs, "mode": mode})
    try:
        spec, m, rd, rs = decode_word(word, address)
    except CPUFault as fault:
        return {**base, "valid": False, "error": fault.message}
    ext = None
    if instruction_length(m) == 2:
        try:
            ext = cpu.memory.read(address + 1)
        except CPUFault:
            return {**base, "valid": False, "error": "extension word is outside memory"}
    return {
        **base,
        "valid": True,
        "mnemonic": spec.mnemonic,
        "text": format_instruction(spec, m, rd, rs, ext),
        "ext": ext,
        "words": [word] if ext is None else [word, ext],
        "summary": spec.summary,
        "operation": spec.operation,
        "category": spec.category,
        "flags_affected": spec.flags,
        "mode_name": MODE_NAMES[m],
        "detail": _detail(cpu, spec, m, rd, rs, ext, address),
    }


def _detail(cpu: CPU, spec: InstructionSpec, m: Mode, rd: int, rs: int, ext: int | None, address: int) -> str:
    reg = cpu.regs.read
    op = spec.opcode
    size = cpu.memory.size

    def src() -> int:
        return reg(rs) if m is Mode.REG else ext

    def ea() -> int:
        if m is Mode.DIRECT:
            return ext
        if m is Mode.INDIRECT:
            return reg(rs)
        return (reg(rs) + ext) & WORD_MASK

    def mem(a: int) -> str:
        return str(cpu.memory.read(a)) if 0 <= a < size else "(outside memory: will fault)"

    if op in _ALU_SYMBOL:
        if op is Opcode.DIV and src() == 0:
            return f"R{rd} ← {reg(rd)} ÷ 0: will fault with DIVIDE_BY_ZERO"
        return f"R{rd} ← {reg(rd)} {_ALU_SYMBOL[op]} {src()}, flags updated"
    if op is Opcode.CMP:
        return f"compare {reg(rd)} with {src()} (computes {reg(rd)} - {src()}, keeps only the flags)"
    if op is Opcode.INC:
        return f"R{rd} ← {reg(rd)} + 1"
    if op is Opcode.DEC:
        return f"R{rd} ← {reg(rd)} - 1"
    if op is Opcode.NOT:
        return f"R{rd} ← NOT {reg(rd)} (0x{reg(rd):04X} → 0x{~reg(rd) & WORD_MASK:04X})"
    if op is Opcode.MOV:
        return f"R{rd} ← {src()}"
    if op is Opcode.LOAD:
        return f"R{rd} ← MEM[0x{ea():04X}] = {mem(ea())}"
    if op is Opcode.STORE:
        a = ea()
        suffix = "" if a < size else " (outside memory: will fault)"
        return f"MEM[0x{a:04X}] ← R{rd} = {reg(rd)}{suffix}"
    sp = cpu.regs.sp
    if op is Opcode.PUSH:
        if sp <= cpu.config.stack_limit:
            return f"push R{rd}: stack is full, will fault with STACK_OVERFLOW"
        return f"SP ← 0x{sp - 1:04X}, MEM[0x{sp - 1:04X}] ← R{rd} = {reg(rd)}"
    if op is Opcode.POP:
        if sp >= size:
            return f"pop into R{rd}: stack is empty, will fault with STACK_UNDERFLOW"
        return f"R{rd} ← MEM[0x{sp:04X}] = {mem(sp)}, SP ← 0x{sp + 1:04X}"
    if op is Opcode.JMP:
        return f"PC ← 0x{src():04X}"
    if op in _COND:
        flag, want = _COND[op]
        now = int(bool(cpu.regs.flags & flag))
        verdict = "will jump" if now == want else "will not jump (falls through)"
        return f"jump to 0x{src():04X} if {flag.name}={want}; {flag.name} is {now}, so it {verdict}"
    if op is Opcode.CALL:
        ret = address + instruction_length(m)
        return f"push return address 0x{ret:04X}, then PC ← 0x{src():04X}"
    if op is Opcode.RET:
        if sp >= size:
            return "return: stack is empty, will fault with STACK_UNDERFLOW"
        return f"PC ← MEM[0x{sp:04X}] = 0x{cpu.memory.read(sp):04X} (return address)"
    if op is Opcode.OUT:
        return f"print R{rd} = {reg(rd)} to the console"
    if op is Opcode.HALT:
        return "stop the processor"
    return "do nothing for one instruction"
