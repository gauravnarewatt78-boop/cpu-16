"""Execution trace: bus events and per-instruction step records.

The visualizer animates *only* these records, so whatever the user sees moving
between components is exactly what the emulator did.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import NamedTuple


class Stage(str, Enum):
    FETCH = "FETCH"
    DECODE = "DECODE"
    EXECUTE = "EXECUTE"
    MEMORY = "MEMORY"
    WRITEBACK = "WRITEBACK"


class Unit(str, Enum):
    """Datapath components that can send or receive a value."""

    PC = "PC"
    IR = "IR"
    SP = "SP"
    FLAGS = "FLAGS"
    MAR = "MAR"
    MDR = "MDR"
    EXT = "EXT"
    REGFILE = "REGFILE"
    ALU = "ALU"
    MEMORY = "MEMORY"
    DECODER = "DECODER"
    CONTROL = "CONTROL"
    CONSOLE = "CONSOLE"


class Bus(str, Enum):
    ADDRESS = "ADDRESS"
    DATA = "DATA"
    INTERNAL = "INTERNAL"
    CONTROL = "CONTROL"


class BusEvent(NamedTuple):
    """One transfer between two units (immutable; a tuple for speed)."""

    stage: Stage
    source: Unit
    dest: Unit
    bus: Bus
    value: int | None
    label: str  # human-readable micro-operation, e.g. "MAR <- PC"


@dataclass(slots=True)
class StepRecord:
    """Everything that happened while executing one instruction."""

    index: int                    # 0-based instruction count since reset
    pc: int                       # address of the instruction
    words: list[int]              # instruction word(+ EXT word) fetched
    text: str = ""                # disassembly, e.g. "ADD R1, #5"
    mnemonic: str = ""
    events: list[BusEvent] = field(default_factory=list)
    reg_changes: dict[str, tuple[int, int]] = field(default_factory=dict)  # name -> (old, new)
    mem_reads: list[int] = field(default_factory=list)                     # data reads (not fetches)
    mem_writes: list[tuple[int, int, int]] = field(default_factory=list)   # (addr, old, new)
    output: list[int] = field(default_factory=list)                        # values sent to console
    cycles: int = 0
    fault: dict | None = None
    halted: bool = False
    internal_before: dict[str, int] = field(default_factory=dict, repr=False)  # MAR/MDR/EXT, for step_back

    def to_dict(self) -> dict:
        return asdict(self)
