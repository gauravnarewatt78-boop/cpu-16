"""Register file and special-purpose registers."""

from __future__ import annotations

from .isa import FLAGS_MASK, NUM_GPRS, WORD_MASK

GPR_NAMES: tuple[str, ...] = tuple(f"R{i}" for i in range(NUM_GPRS))
SPECIAL_NAMES: tuple[str, ...] = ("PC", "SP", "IR", "FLAGS")
#: Programmer-visible registers, in display order.
REGISTER_NAMES: tuple[str, ...] = GPR_NAMES + SPECIAL_NAMES
#: Micro-architectural latches; shown by the visualizer, not part of the ISA.
INTERNAL_NAMES: tuple[str, ...] = ("MAR", "MDR", "EXT")


class RegisterFile:
    """R0-R7 plus PC, SP, IR and FLAGS. Every value is kept to 16 bits."""

    def __init__(self) -> None:
        self._values: dict[str, int] = {}
        self.internal: dict[str, int] = {}
        self.reset(sp=0)

    def reset(self, *, sp: int, pc: int = 0) -> None:
        self._values = {name: 0 for name in REGISTER_NAMES}
        self._values["SP"] = sp & 0x1FFFF  # SP may equal memory_size (65536 = empty stack)
        self._values["PC"] = pc & WORD_MASK
        self.internal = {name: 0 for name in INTERNAL_NAMES}

    # -- named access ------------------------------------------------------- #
    def get(self, name: str) -> int:
        try:
            return self._values[name]
        except KeyError:
            raise KeyError(f"unknown register {name!r}") from None

    def set(self, name: str, value: int) -> None:
        if name not in self._values:
            raise KeyError(f"unknown register {name!r}")
        if name == "FLAGS":
            value &= FLAGS_MASK
        elif name == "SP":
            value &= 0x1FFFF
        else:
            value &= WORD_MASK
        self._values[name] = value

    # -- general-purpose access by index ------------------------------------ #
    def read(self, index: int) -> int:
        return self._values[GPR_NAMES[index]]

    def write(self, index: int, value: int) -> None:
        self.set(GPR_NAMES[index], value)

    # -- convenience -------------------------------------------------------- #
    @property
    def pc(self) -> int:
        return self._values["PC"]

    @pc.setter
    def pc(self, value: int) -> None:
        self.set("PC", value)

    @property
    def sp(self) -> int:
        return self._values["SP"]

    @property
    def flags(self) -> int:
        return self._values["FLAGS"]

    def snapshot(self) -> dict[str, int]:
        return dict(self._values)
