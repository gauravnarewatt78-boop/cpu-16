"""Arithmetic Logic Unit.

A pure function of its inputs: ``execute(op, a, b) -> ALUResult``. It never
touches CPU state, which makes every flag rule easy to test exhaustively.

Every ALU operation writes all four flags (see docs/ARCHITECTURE.md section 6):

=======  =====================================================================
Flag     Rule
=======  =====================================================================
Z        result == 0
N        bit 15 of result
C        ADD: carry out of bit 15. SUB/CMP: borrow (a < b unsigned).
         MUL: product > 0xFFFF. Shifts: last bit shifted out. Others: 0.
V        ADD: operands share a sign and the result's sign differs.
         SUB: operands differ in sign and the result's sign differs from a.
         MUL: same as C. Others: 0.
=======  =====================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .faults import CPUFault, FaultCode
from .isa import SIGN_BIT, WORD_MASK, Flag


class ALUOp(str, Enum):
    ADD = "ADD"
    SUB = "SUB"
    MUL = "MUL"
    DIV = "DIV"
    AND = "AND"
    OR = "OR"
    XOR = "XOR"
    NOT = "NOT"
    SHL = "SHL"
    SHR = "SHR"


SYMBOLS = {ALUOp.ADD: "+", ALUOp.SUB: "-", ALUOp.MUL: "*", ALUOp.DIV: "/", ALUOp.AND: "&",
           ALUOp.OR: "|", ALUOp.XOR: "^", ALUOp.NOT: "~", ALUOp.SHL: "<<", ALUOp.SHR: ">>"}


@dataclass(frozen=True)
class ALUResult:
    value: int
    flags: int

    @property
    def z(self) -> bool:
        return bool(self.flags & Flag.Z)

    @property
    def c(self) -> bool:
        return bool(self.flags & Flag.C)

    @property
    def n(self) -> bool:
        return bool(self.flags & Flag.N)

    @property
    def v(self) -> bool:
        return bool(self.flags & Flag.V)


def _flags(result: int, carry: bool = False, overflow: bool = False) -> int:
    f = 0
    if result == 0:
        f |= Flag.Z
    if carry:
        f |= Flag.C
    if result & SIGN_BIT:
        f |= Flag.N
    if overflow:
        f |= Flag.V
    return int(f)


def execute(op: ALUOp, a: int, b: int = 0) -> ALUResult:
    """Compute ``a op b`` on 16-bit operands. Raises DIVIDE_BY_ZERO for DIV by 0."""
    a &= WORD_MASK
    b &= WORD_MASK
    match op:
        case ALUOp.ADD:
            full = a + b
            r = full & WORD_MASK
            return ALUResult(r, _flags(r, full > WORD_MASK, bool((a ^ r) & (b ^ r) & SIGN_BIT)))
        case ALUOp.SUB:
            r = (a - b) & WORD_MASK
            return ALUResult(r, _flags(r, a < b, bool((a ^ b) & (a ^ r) & SIGN_BIT)))
        case ALUOp.MUL:
            full = a * b
            r = full & WORD_MASK
            big = full > WORD_MASK
            return ALUResult(r, _flags(r, big, big))
        case ALUOp.DIV:
            if b == 0:
                raise CPUFault(FaultCode.DIVIDE_BY_ZERO, f"division of {a} by zero")
            r = a // b
            return ALUResult(r, _flags(r))
        case ALUOp.AND:
            r = a & b
            return ALUResult(r, _flags(r))
        case ALUOp.OR:
            r = a | b
            return ALUResult(r, _flags(r))
        case ALUOp.XOR:
            r = a ^ b
            return ALUResult(r, _flags(r))
        case ALUOp.NOT:
            r = ~a & WORD_MASK
            return ALUResult(r, _flags(r))
        case ALUOp.SHL:
            n = b & 0xF
            r = (a << n) & WORD_MASK
            carry = n > 0 and bool((a >> (16 - n)) & 1)
            return ALUResult(r, _flags(r, carry))
        case ALUOp.SHR:
            n = b & 0xF
            r = a >> n
            carry = n > 0 and bool((a >> (n - 1)) & 1)
            return ALUResult(r, _flags(r, carry))
    raise ValueError(f"unknown ALU operation {op!r}")  # pragma: no cover
