"""Number formatting shared by the register monitor, memory monitor and API."""

from __future__ import annotations

from .isa import WORD_MASK, Flag, to_signed


def hex16(value: int) -> str:
    return f"0x{value & WORD_MASK:04X}"


def bin16(value: int, grouped: bool = True) -> str:
    bits = f"{value & WORD_MASK:016b}"
    return " ".join(bits[i:i + 4] for i in range(0, 16, 4)) if grouped else bits


def word_views(value: int) -> dict:
    """All the ways the UI can show one 16-bit word."""
    value &= WORD_MASK
    return {"value": value, "hex": hex16(value), "dec": value, "signed": to_signed(value), "bin": bin16(value)}


def flags_dict(flags: int) -> dict[str, bool]:
    return {f.name: bool(flags & f) for f in (Flag.Z, Flag.C, Flag.N, Flag.V)}


def flags_text(flags: int) -> str:
    """e.g. 'Z c n V': upper case = set, lower case = clear."""
    return " ".join(name if on else name.lower() for name, on in flags_dict(flags).items())
