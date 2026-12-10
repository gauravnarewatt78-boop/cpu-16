"""Word-addressed RAM with bounds checking."""

from __future__ import annotations

from collections.abc import Iterable

from .faults import CPUFault, EmulatorError, FaultCode
from .formatting import word_views
from .isa import WORD_MASK


class Memory:
    def __init__(self, size: int) -> None:
        self.size = size
        self._words = [0] * size

    def _check(self, address: int, action: str) -> None:
        if not 0 <= address < self.size:
            raise CPUFault(
                FaultCode.MEMORY_FAULT,
                f"{action} at address 0x{address:04X} is outside memory (0x0000-0x{self.size - 1:04X})",
                address,
            )

    def read(self, address: int, action: str = "read") -> int:
        self._check(address, action)
        return self._words[address]

    def write(self, address: int, value: int) -> None:
        self._check(address, "write")
        self._words[address] = value & WORD_MASK

    def load(self, words: Iterable[int], origin: int = 0) -> None:
        """Copy words into memory starting at origin (API-level; not a CPU access)."""
        words = list(words)
        if origin < 0 or origin + len(words) > self.size:
            raise EmulatorError(
                f"program of {len(words)} words at 0x{origin:04X} does not fit in {self.size}-word memory"
            )
        for offset, word in enumerate(words):
            if not 0 <= word <= WORD_MASK:
                raise EmulatorError(f"word {word} at offset {offset} is not a 16-bit value")
            self._words[origin + offset] = word

    def clear(self) -> None:
        self._words = [0] * self.size

    def dump(self, start: int = 0, length: int | None = None) -> list[int]:
        end = self.size if length is None else min(self.size, start + length)
        return self._words[max(0, start):end]

    def view(self, start: int = 0, length: int = 64) -> list[dict]:
        """Rows for the memory monitor: address plus hex/dec/signed/binary views."""
        start = max(0, min(start, self.size))
        return [{"address": start + i, **word_views(w)} for i, w in enumerate(self.dump(start, length))]
