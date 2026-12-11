"""The bundled sample programs (one .asm file each)."""

from __future__ import annotations

from pathlib import Path

_DIR = Path(__file__).resolve().parent

#: (id, title, what it demonstrates) in menu order; the file is <id>.asm
CATALOG = [
    ("01_arithmetic", "Addition & subtraction", "ADD/SUB/INC and the Z, C, N, V flags, plus 32-bit addition with carry"),
    ("02_multiply", "Multiplication by repeated addition", "A counted loop, checked against the MUL instruction"),
    ("03_fibonacci", "Fibonacci sequence", "Loop with register shuffling; results stored to an array in memory"),
    ("04_sort", "Bubble sort", "Indexed addressing, LOAD/STORE and nested loops"),
    ("05_branching", "Loops & conditional branching", "JZ, JN, JNZ and JMP to classify signed numbers"),
    ("06_stack", "Stack operations", "PUSH/POP to reverse an array; recursive CALL/RET for 5!"),
    ("07_calculator", "Calculator", "Jump-table style dispatch, subroutines and software error handling"),
]


def load_all() -> list[dict]:
    return [
        {"id": pid, "title": title, "summary": summary, "source": (_DIR / f"{pid}.asm").read_text()}
        for pid, title, summary in CATALOG
    ]
