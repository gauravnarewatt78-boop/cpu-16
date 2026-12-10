"""Fault model.

A *CPU fault* is something the emulated program did wrong (illegal opcode, bad
address, ...). It stops the processor in the FAULTED state; it is never a crash
of the emulator. An *emulator error* is misuse of the Python API (bad config,
loading a program that does not fit) and is raised as an ordinary exception.
"""

from __future__ import annotations

from enum import Enum


class FaultCode(str, Enum):
    ILLEGAL_INSTRUCTION = "ILLEGAL_INSTRUCTION"
    MEMORY_FAULT = "MEMORY_FAULT"
    DIVIDE_BY_ZERO = "DIVIDE_BY_ZERO"
    STACK_OVERFLOW = "STACK_OVERFLOW"
    STACK_UNDERFLOW = "STACK_UNDERFLOW"


class CPUFault(Exception):
    """Raised inside the CPU when the running program faults."""

    def __init__(self, code: FaultCode, message: str, address: int | None = None):
        super().__init__(f"{code.value}: {message}")
        self.code = code
        self.message = message
        self.address = address  # offending memory address, if any

    def to_dict(self) -> dict:
        return {"code": self.code.value, "message": self.message, "address": self.address}


class EmulatorError(ValueError):
    """Misuse of the emulator API (configuration, loading)."""
