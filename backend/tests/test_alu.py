"""ALU and flag rules, checked against an independent reference model.

The reference computes flags from mathematical integers (is the signed result
in range? is the unsigned result in range?) rather than with the bit tricks the
ALU uses, so the two implementations check each other.
"""

import random

import pytest

from cpu16 import CPUFault, FaultCode
from cpu16.alu import ALUOp, execute
from cpu16.isa import to_signed

EDGES = [0, 1, 2, 0x7FFE, 0x7FFF, 0x8000, 0x8001, 0xFFFE, 0xFFFF, 0x00FF, 0xFF00, 0x5555, 0xAAAA, 0x1234]
rng = random.Random(1234)
PAIRS = [(a, b) for a in EDGES for b in EDGES] + [(rng.randrange(65536), rng.randrange(65536)) for _ in range(3000)]


def ref_flags(r, c=False, v=False):
    return dict(z=r == 0, n=r >= 0x8000, c=c, v=v)


def got(res):
    return dict(z=res.z, n=res.n, c=res.c, v=res.v)


def test_add_matches_reference():
  for a, b in PAIRS:
    r = (a + b) % 65536
    s = to_signed(a) + to_signed(b)
    res = execute(ALUOp.ADD, a, b)
    assert res.value == r
    assert got(res) == ref_flags(r, c=a + b > 0xFFFF, v=not -32768 <= s <= 32767)


def test_sub_matches_reference():
  for a, b in PAIRS:
    r = (a - b) % 65536
    s = to_signed(a) - to_signed(b)
    res = execute(ALUOp.SUB, a, b)
    assert res.value == r
    assert got(res) == ref_flags(r, c=a < b, v=not -32768 <= s <= 32767)


def test_mul_matches_reference():
  for a, b in PAIRS:
    p = a * b
    res = execute(ALUOp.MUL, a, b)
    assert res.value == p % 65536
    assert got(res) == ref_flags(p % 65536, c=p > 0xFFFF, v=p > 0xFFFF)


def test_div_matches_reference():
  for a, b in (p for p in PAIRS if p[1]):
    res = execute(ALUOp.DIV, a, b)
    assert res.value == a // b and got(res) == ref_flags(a // b)


def test_div_by_zero_faults():
    with pytest.raises(CPUFault) as exc:
        execute(ALUOp.DIV, 10, 0)
    assert exc.value.code is FaultCode.DIVIDE_BY_ZERO


@pytest.mark.parametrize("op,fn", [(ALUOp.AND, lambda a, b: a & b), (ALUOp.OR, lambda a, b: a | b),
                                   (ALUOp.XOR, lambda a, b: a ^ b)])
def test_bitwise_ops_clear_c_and_v(op, fn):
    for a, b in PAIRS[:500]:
        res = execute(op, a, b)
        assert res.value == fn(a, b) and got(res) == ref_flags(fn(a, b))


def test_not():
    for a in EDGES:
        res = execute(ALUOp.NOT, a)
        assert res.value == 0xFFFF - a and got(res) == ref_flags(0xFFFF - a)


@pytest.mark.parametrize("a", EDGES)
@pytest.mark.parametrize("n", range(16))
def test_shl(a, n):
    full = a << n
    res = execute(ALUOp.SHL, a, n)
    assert res.value == full % 65536
    carry = n > 0 and bool((full >> 16) & 1)
    assert got(res) == ref_flags(full % 65536, c=carry)


@pytest.mark.parametrize("a", EDGES)
@pytest.mark.parametrize("n", range(16))
def test_shr(a, n):
    res = execute(ALUOp.SHR, a, n)
    assert res.value == a >> n
    carry = n > 0 and bool(a & (1 << (n - 1)))
    assert got(res) == ref_flags(a >> n, c=carry)


def test_shift_count_uses_low_four_bits():
    assert execute(ALUOp.SHL, 1, 0x11).value == 2
    assert execute(ALUOp.SHR, 0x8000, 0xFFFF).value == 1


# Hand-checked textbook cases, kept as readable documentation of the rules.
@pytest.mark.parametrize("op,a,b,value,flags", [
    (ALUOp.ADD, 0x7FFF, 1, 0x8000, "NV"),     # signed overflow: +32767 + 1
    (ALUOp.ADD, 0xFFFF, 1, 0x0000, "ZC"),     # unsigned carry: -1 + 1 = 0
    (ALUOp.ADD, 0x8000, 0x8000, 0x0000, "ZCV"),  # -32768 + -32768
    (ALUOp.SUB, 5, 5, 0, "Z"),
    (ALUOp.SUB, 3, 5, 0xFFFE, "CN"),          # borrow, result -2
    (ALUOp.SUB, 0x8000, 1, 0x7FFF, "V"),      # -32768 - 1 overflows
    (ALUOp.SUB, 0x7FFF, 0xFFFF, 0x8000, "CNV"),  # 32767 - (-1) overflows
    (ALUOp.MUL, 0x0100, 0x0100, 0x0000, "ZCV"),
    (ALUOp.SHL, 0x8001, 1, 0x0002, "C"),
    (ALUOp.SHR, 0x0001, 1, 0x0000, "ZC"),
])
def test_documented_flag_cases(op, a, b, value, flags):
    res = execute(op, a, b)
    assert res.value == value
    assert "".join(f for f in "ZCNV" if getattr(res, f.lower())) == flags
