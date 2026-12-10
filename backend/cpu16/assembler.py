"""Two-pass assembler for CPU-16 assembly language.

Pass 1 parses every line, records label addresses and sizes each statement
(an instruction's size follows from its operand syntax alone). Pass 2
evaluates expressions against the finished symbol table and encodes.

User mistakes never raise: every error is collected with its line and column
in ``AssemblyResult.errors`` so the editor can show them all at once.

Syntax summary (see docs/ARCHITECTURE.md section 8)::

    label:  MNEMONIC operand, operand   ; comment
    Operands:  R0-R7 | #expr | [expr] | [Rn] | [Rn+expr] | [Rn-expr] | expr (jump targets)
    Values:    42  -5  0x2A  0b101010  'A'  label  label+2
    Directives: .org expr   .word expr, ...   .space n   .equ NAME, expr
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .isa import ADDRESS_SPACE, BY_MNEMONIC, WORD_MASK, Form, InstructionSpec, Mode, Opcode, encode_word

REGISTER_RE = re.compile(r"^[Rr]([0-7])$")
SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
LABEL_RE = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*:")
INDEX_RE = re.compile(r"^\s*[Rr]([0-7])(?![A-Za-z0-9_])\s*(.*)$")
TOKEN_RE = re.compile(
    r"\s*(?:(?P<num>0[xX][0-9A-Fa-f_]+|0[bB][01_]+|[0-9][0-9_]*)"
    r"|(?P<chr>'(?:\\.|[^'\\])')|(?P<sym>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>[+\-]))"
)
SPECIAL_REGS = {"SP", "PC", "IR", "FLAGS"}
DIRECTIVES = {".org", ".word", ".space", ".equ"}
ESCAPES = {"n": 10, "t": 9, "r": 13, "0": 0, "\\": 92, "'": 39}

SYNTAX = {
    Form.NONE: "",
    Form.REG: "Rd",
    Form.REG_SRC: "Rd, Rs|#imm",
    Form.REG_MEM: "Rd, [addr]|[Rs]|[Rs+offset]",
    Form.MEM_REG: "[addr]|[Rs]|[Rs+offset], Rd",
    Form.TARGET: "label|address|Rs",
}
OPERAND_COUNT = {Form.NONE: 0, Form.REG: 1, Form.REG_SRC: 2, Form.REG_MEM: 2, Form.MEM_REG: 2, Form.TARGET: 1}


# --------------------------------------------------------------------------- #
# Public result types
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class AsmError:
    line: int
    column: int
    message: str

    def __str__(self) -> str:
        return f"line {self.line}, col {self.column}: {self.message}"


class AssemblyError(Exception):
    def __init__(self, errors: list[AsmError]):
        super().__init__("\n".join(map(str, errors)))
        self.errors = errors


@dataclass
class ListingEntry:
    line: int
    address: int | None
    words: list[int]
    source: str


@dataclass
class AssemblyResult:
    image: list[int]                  # memory image starting at address 0
    symbols: dict[str, int]
    listing: list[ListingEntry]
    source_map: dict[int, int]        # address of each instruction/data statement -> source line
    errors: list[AsmError]

    @property
    def ok(self) -> bool:
        return not self.errors


# --------------------------------------------------------------------------- #
# Internal AST
# --------------------------------------------------------------------------- #
class _Fail(Exception):
    def __init__(self, message: str, column: int):
        super().__init__(message)
        self.message, self.column = message, column


@dataclass
class _Expr:
    terms: list[tuple[int, int | str, int]]  # (sign, number-or-symbol, column)
    column: int

    def evaluate(self, symbols: dict[str, int], context: str = "") -> int:
        total = 0
        for sign, term, col in self.terms:
            if isinstance(term, str):
                if term not in symbols:
                    raise _Fail(f"undefined symbol '{term}'{context}", col)
                term = symbols[term]
            total += sign * term
        return total


@dataclass
class _Reg:
    index: int
    column: int


@dataclass
class _Imm:
    expr: _Expr
    hashed: bool  # written with '#'
    column: int


@dataclass
class _Mem:
    base: int | None     # register index for [Rn] / [Rn+x]
    expr: _Expr | None   # address or offset
    column: int

    @property
    def mode(self) -> Mode:
        if self.base is None:
            return Mode.DIRECT
        return Mode.INDIRECT if self.expr is None else Mode.INDEXED


_Operand = _Reg | _Imm | _Mem


@dataclass
class _Stmt:
    line: int
    kind: str                 # "instr" | "word" | "space" | "label" | "org"
    address: int
    size: int
    source: str
    column: int = 1
    spec: InstructionSpec | None = None
    operands: list[_Operand] = field(default_factory=list)
    exprs: list[_Expr] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Lexing helpers
# --------------------------------------------------------------------------- #
def _strip_comment(line: str) -> str:
    in_quote = escape = False
    for i, ch in enumerate(line):
        if in_quote:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == "'":
                in_quote = False
        elif ch == "'":
            in_quote = True
        elif ch == ";":
            return line[:i]
    return line


def _split_operands(text: str, base_col: int) -> list[tuple[str, int]]:
    """Split on top-level commas; returns (operand_text, 1-based column)."""
    if not text.strip():
        return []
    parts, depth, start, in_quote, escape = [], 0, 0, False, False
    for i, ch in enumerate(text):
        if in_quote:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == "'":
                in_quote = False
        elif ch == "'":
            in_quote = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append((text[start:i], start))
            start = i + 1
    parts.append((text[start:], start))
    out = []
    for raw, off in parts:
        lead = len(raw) - len(raw.lstrip())
        out.append((raw.strip(), base_col + off + lead))
    return out


def _parse_number(tok: str, col: int) -> int:
    t = tok.replace("_", "")
    try:
        if t[:2].lower() == "0x":
            return int(t[2:], 16)
        if t[:2].lower() == "0b":
            return int(t[2:], 2)
        return int(t, 10)
    except ValueError:
        raise _Fail(f"invalid number '{tok}'", col) from None


def _parse_char(tok: str, col: int) -> int:
    body = tok[1:-1]
    if body.startswith("\\"):
        if body[1] not in ESCAPES:
            raise _Fail(f"unknown escape '{body}'", col)
        return ESCAPES[body[1]]
    return ord(body)


def _parse_expr(text: str, column: int) -> _Expr:
    stripped = text.strip()
    column += len(text) - len(text.lstrip())
    if not stripped:
        raise _Fail("missing value", column)
    terms: list[tuple[int, int | str, int]] = []
    pos, sign, expect_term = 0, 1, True
    while pos < len(stripped):
        m = TOKEN_RE.match(stripped, pos)
        if not m:
            raise _Fail(f"unexpected '{stripped[pos:].strip()}' in expression", column + pos)
        tok_col = column + m.start(m.lastgroup)
        pos = m.end()
        if m["op"]:
            s = -1 if m["op"] == "-" else 1
            if expect_term:
                sign *= s
            else:
                sign, expect_term = s, True
            continue
        if not expect_term:
            raise _Fail("missing '+' or '-' between values", tok_col)
        if m["num"]:
            term: int | str = _parse_number(m["num"], tok_col)
        elif m["chr"]:
            term = _parse_char(m["chr"], tok_col)
        else:
            term = m["sym"]
            if REGISTER_RE.match(term) or term.upper() in SPECIAL_REGS:
                raise _Fail(f"register '{term}' cannot be used inside an expression", tok_col)
        terms.append((sign, term, tok_col))
        sign, expect_term = 1, False
    if expect_term:
        raise _Fail("expression ends with an operator", column + len(stripped))
    return _Expr(terms, column)


def _parse_operand(text: str, col: int) -> _Operand:
    if not text:
        raise _Fail("empty operand", col)
    if m := REGISTER_RE.match(text):
        return _Reg(int(m[1]), col)
    if text.upper() in SPECIAL_REGS:
        raise _Fail(f"{text.upper()} cannot be used as an operand; only R0-R7 are general-purpose registers", col)
    if re.match(r"^[Rr]\d+$", text):
        raise _Fail(f"unknown register '{text}' (registers are R0-R7)", col)
    if text.startswith("#"):
        return _Imm(_parse_expr(text[1:], col + 1), True, col)
    if text.startswith("["):
        if not text.endswith("]"):
            raise _Fail("missing ']' in memory operand", col)
        inner = text[1:-1]
        if not inner.strip():
            raise _Fail("empty memory operand '[]'", col)
        if m := INDEX_RE.match(inner):
            rest = m[2]
            if not rest.strip():
                return _Mem(int(m[1]), None, col)
            if rest.strip()[0] not in "+-":
                raise _Fail("expected '+' or '-' after the register in a memory operand", col + 1 + m.start(2))
            return _Mem(int(m[1]), _parse_expr(rest, col + 1 + m.start(2)), col)
        return _Mem(None, _parse_expr(inner, col + 1), col)
    if text.endswith("]"):
        raise _Fail("missing '[' in memory operand", col)
    return _Imm(_parse_expr(text, col), False, col)


def _ext_words(op: _Operand) -> int:
    if isinstance(op, _Imm):
        return 1
    if isinstance(op, _Mem):
        return 0 if op.mode is Mode.INDIRECT else 1
    return 0


def _ranged(value: int, lo: int, hi: int, what: str, col: int) -> int:
    if not lo <= value <= hi:
        raise _Fail(f"{what} {value} is out of range ({lo}..{hi})", col)
    return value & WORD_MASK


def _reserved(name: str) -> bool:
    return bool(REGISTER_RE.match(name)) or name.upper() in SPECIAL_REGS or name.upper() in BY_MNEMONIC


# --------------------------------------------------------------------------- #
# Encoding (pass 2)
# --------------------------------------------------------------------------- #
def _need_reg(op: _Operand, what: str) -> int:
    if not isinstance(op, _Reg):
        raise _Fail(f"{what} must be a register (R0-R7)", op.column)
    return op.index


def _encode(st: _Stmt, symbols: dict[str, int]) -> list[int]:
    spec, ops = st.spec, st.operands
    form, mn = spec.form, spec.mnemonic
    want = OPERAND_COUNT[form]
    if len(ops) != want:
        usage = f"{mn} {SYNTAX[form]}".strip()
        raise _Fail(f"{mn} takes {want} operand{'s' if want != 1 else ''} ({usage}), got {len(ops)}", st.column)

    rd = rs = 0
    mode = Mode.REG
    ext: int | None = None

    def mem(op: _Operand) -> None:
        nonlocal rs, mode, ext
        if not isinstance(op, _Mem):
            raise _Fail(f"{mn} needs a memory operand: [addr], [Rs] or [Rs+offset]", op.column)
        mode = op.mode
        if op.base is not None:
            rs = op.base
        if mode is Mode.DIRECT:
            ext = _ranged(op.expr.evaluate(symbols), 0, WORD_MASK, "address", op.expr.column)
        elif mode is Mode.INDEXED:
            ext = _ranged(op.expr.evaluate(symbols), -32768, WORD_MASK, "offset", op.expr.column)

    if form is Form.REG:
        rd = _need_reg(ops[0], f"{mn}'s operand")
    elif form is Form.REG_SRC:
        rd = _need_reg(ops[0], f"{mn}'s first operand")
        src = ops[1]
        if isinstance(src, _Reg):
            rs = src.index
        elif isinstance(src, _Mem):
            raise _Fail(f"{mn} works on registers only; LOAD the value into a register first", src.column)
        elif not src.hashed:
            raise _Fail("immediate values need a '#', e.g. #5 or #label", src.column)
        else:
            mode = Mode.IMM
            value = src.expr.evaluate(symbols)
            if spec.opcode in (Opcode.SHL, Opcode.SHR):
                ext = _ranged(value, 0, 15, "shift count", src.expr.column)
            else:
                ext = _ranged(value, -32768, WORD_MASK, "immediate", src.expr.column)
    elif form is Form.REG_MEM:
        rd = _need_reg(ops[0], f"{mn}'s first operand")
        mem(ops[1])
    elif form is Form.MEM_REG:
        if isinstance(ops[0], _Reg) and isinstance(ops[1], _Mem):
            raise _Fail(f"operands are reversed: write {mn} [address], Rd (destination first)", ops[0].column)
        mem(ops[0])
        rd = _need_reg(ops[1], f"{mn}'s second operand")
    elif form is Form.TARGET:
        target = ops[0]
        if isinstance(target, _Reg):
            rs = target.index
        elif isinstance(target, _Mem):
            raise _Fail(f"{mn} takes a label, address or register, not a memory operand", target.column)
        else:
            mode = Mode.IMM
            ext = _ranged(target.expr.evaluate(symbols), 0, WORD_MASK, "jump target", target.expr.column)

    word = encode_word(spec.opcode, rd, rs, mode)
    return [word] if ext is None else [word, ext]


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def assemble(source: str) -> AssemblyResult:
    errors: list[AsmError] = []
    symbols: dict[str, int] = {}
    defined_on: dict[str, int] = {}
    stmts: list[_Stmt] = []
    loc = 0
    overflow_reported = False

    def define(name: str, value: int, lineno: int, col: int) -> None:
        if _reserved(name):
            raise _Fail(f"'{name}' is a reserved word and cannot be used as a name", col)
        if name in symbols:
            raise _Fail(f"'{name}' is already defined on line {defined_on[name]}", col)
        symbols[name], defined_on[name] = value, lineno

    # ---------------- pass 1 ---------------- #
    for lineno, raw in enumerate(source.splitlines(), start=1):
        code = _strip_comment(raw)
        pos = 0
        had_label = False
        try:
            while m := LABEL_RE.match(code, pos):
                define(m[1], loc, lineno, m.start(1) + 1)
                pos, had_label = m.end(), True
        except _Fail as e:
            errors.append(AsmError(lineno, e.column, e.message))
            continue

        rest = code[pos:]
        body = rest.strip()
        if not body:
            if had_label:
                stmts.append(_Stmt(lineno, "label", loc, 0, raw))
            continue
        col = pos + len(rest) - len(rest.lstrip()) + 1
        word, _, operand_text = body.partition(" ")
        if "\t" in word:
            word, _, more = word.partition("\t")
            operand_text = more + " " + operand_text
        operand_col = col + len(body) - len(operand_text) if operand_text else col + len(word)

        try:
            lower = word.lower()
            if lower.startswith("."):
                if lower not in DIRECTIVES:
                    raise _Fail(f"unknown directive '{word}' (expected one of {', '.join(sorted(DIRECTIVES))})", col)
                ops = _split_operands(operand_text, operand_col)
                if lower == ".org":
                    if len(ops) != 1:
                        raise _Fail(".org takes one address", col)
                    value = _parse_expr(*ops[0]).evaluate(symbols, " (.org values must be defined earlier)")
                    loc = _ranged(value, 0, WORD_MASK, ".org address", ops[0][1])
                    stmts.append(_Stmt(lineno, "org", loc, 0, raw, col))
                elif lower == ".word":
                    if not ops:
                        raise _Fail(".word needs at least one value", col)
                    exprs = [_parse_expr(t, c) for t, c in ops]
                    stmts.append(_Stmt(lineno, "word", loc, len(exprs), raw, col, exprs=exprs))
                    loc += len(exprs)
                elif lower == ".space":
                    if len(ops) != 1:
                        raise _Fail(".space takes one count", col)
                    n = _parse_expr(*ops[0]).evaluate(symbols, " (.space counts must be defined earlier)")
                    if not 0 <= n <= ADDRESS_SPACE:
                        raise _Fail(f".space count {n} is out of range (0..{ADDRESS_SPACE})", ops[0][1])
                    stmts.append(_Stmt(lineno, "space", loc, n, raw, col))
                    loc += n
                else:  # .equ
                    if len(ops) != 2:
                        raise _Fail(".equ takes a name and a value: .equ NAME, value", col)
                    name, name_col = ops[0]
                    if not SYMBOL_RE.match(name):
                        raise _Fail(f"invalid name '{name}'", name_col)
                    value = _parse_expr(*ops[1]).evaluate(symbols, " (.equ values must be defined earlier)")
                    define(name, value, lineno, name_col)
            else:
                spec = BY_MNEMONIC.get(word.upper())
                if spec is None:
                    raise _Fail(f"unknown instruction '{word}'", col)
                operands = [_parse_operand(t, c) for t, c in _split_operands(operand_text, operand_col)]
                size = 1 + sum(_ext_words(op) for op in operands)
                stmts.append(_Stmt(lineno, "instr", loc, size, raw, col, spec=spec, operands=operands))
                loc += size
        except _Fail as e:
            errors.append(AsmError(lineno, e.column, e.message))

        if loc > ADDRESS_SPACE and not overflow_reported:
            errors.append(AsmError(lineno, col, f"program exceeds the {ADDRESS_SPACE}-word address space"))
            overflow_reported = True

    # ---------------- pass 2 ---------------- #
    image: dict[int, int] = {}
    owner: dict[int, int] = {}
    listing: list[ListingEntry] = []
    source_map: dict[int, int] = {}
    for st in stmts:
        words: list[int] = []
        try:
            if st.kind == "instr":
                words = _encode(st, symbols)
            elif st.kind == "word":
                words = [_ranged(e.evaluate(symbols), -32768, WORD_MASK, "value", e.column) for e in st.exprs]
            elif st.kind == "space":
                words = [0] * st.size
            for i, w in enumerate(words):
                addr = st.address + i
                if addr >= ADDRESS_SPACE:
                    raise _Fail("statement extends past the end of the address space", st.column)
                if addr in owner:
                    raise _Fail(f"address 0x{addr:04X} is already used by line {owner[addr]}", st.column)
            for i, w in enumerate(words):
                image[st.address + i] = w
                owner[st.address + i] = st.line
        except _Fail as e:
            errors.append(AsmError(st.line, e.column, e.message))
            words = []
        if words and st.kind in ("instr", "word"):
            source_map[st.address] = st.line
        listing.append(ListingEntry(st.line, st.address if st.kind != "org" else None, words, st.source))

    errors.sort(key=lambda e: (e.line, e.column))
    flat = [0] * (max(image) + 1 if image else 0)
    for addr, w in image.items():
        flat[addr] = w
    return AssemblyResult(flat, symbols, listing, source_map, errors)


def assemble_or_raise(source: str) -> AssemblyResult:
    result = assemble(source)
    if not result.ok:
        raise AssemblyError(result.errors)
    return result
