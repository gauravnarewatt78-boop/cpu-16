"""One emulator session: a CPU, the program assembled into it, and JSON views of both."""

from __future__ import annotations

import threading
import time

from cpu16 import CPU, MachineConfig
from cpu16.assembler import AssemblyResult, assemble
from cpu16.formatting import flags_dict
from cpu16.trace import StepRecord

from .explain import describe

#: Records returned with a run (older ones only update memory/registers).
RUN_TAIL = 100


def record_json(rec: StepRecord) -> dict:
    return {
        "index": rec.index,
        "pc": rec.pc,
        "words": rec.words,
        "text": rec.text,
        "mnemonic": rec.mnemonic,
        "events": [
            {"stage": e.stage.value, "source": e.source.value, "dest": e.dest.value,
             "bus": e.bus.value, "value": e.value, "label": e.label}
            for e in rec.events
        ],
        "reg_changes": {k: list(v) for k, v in rec.reg_changes.items()},
        "mem_reads": rec.mem_reads,
        "mem_writes": [list(w) for w in rec.mem_writes],
        "output": rec.output,
        "cycles": rec.cycles,
        "fault": rec.fault,
        "halted": rec.halted,
    }


class Session:
    def __init__(self, memory_size: int = 4096, stack_size: int = 256) -> None:
        self.cpu = CPU(MachineConfig(memory_size=memory_size, stack_size=stack_size, history_limit=5000))
        self.assembly: AssemblyResult | None = None
        self.image: list[int] = []
        self.lock = threading.Lock()
        self.touched = time.monotonic()

    # ------------------------------------------------------------------ #
    @property
    def source_map(self) -> dict[int, int]:
        return self.assembly.source_map if self.assembly else {}

    def state(self) -> dict:
        cpu = self.cpu
        pc = cpu.regs.pc
        return {
            "status": cpu.status.value,
            "fault": cpu.fault.to_dict() if cpu.fault else None,
            "registers": cpu.regs.snapshot(),
            "internal": dict(cpu.regs.internal),
            "flags": flags_dict(cpu.regs.flags),
            "steps": cpu.steps,
            "cycles": cpu.cycles,
            "output": list(cpu.output),
            "memory_map": cpu.memory_map(),
            "config": {"memory_size": cpu.config.memory_size, "stack_size": cpu.config.stack_size},
            "line": self.source_map.get(pc),
            "next": describe(cpu, pc, self.source_map),
            "program_loaded": self.assembly is not None,
        }

    def memory(self, start: int = 0, length: int | None = None) -> list[int]:
        return self.cpu.memory.dump(start, length)

    # ------------------------------------------------------------------ #
    def configure(self, memory_size: int, stack_size: int) -> dict:
        new = CPU(MachineConfig(memory_size=memory_size, stack_size=stack_size, history_limit=5000))
        if len(self.image) > memory_size:
            self.assembly, self.image = None, []
        self.cpu = new
        self.cpu.load_program(self.image)
        return {"state": self.state(), "memory": self.memory()}

    def assemble(self, source: str) -> dict:
        result = assemble(source)
        errors = [{"line": e.line, "column": e.column, "message": e.message} for e in result.errors]
        if result.ok and len(result.image) > self.cpu.config.memory_size:
            errors.append({"line": 1, "column": 1, "message":
                           f"program needs {len(result.image)} words but memory has {self.cpu.config.memory_size}"})
        ok = not errors
        if ok:
            self.assembly, self.image = result, result.image
            self.cpu.load_program(self.image)
        return {
            "ok": ok,
            "errors": errors,
            "listing": [{"line": e.line, "address": e.address, "words": e.words, "source": e.source}
                        for e in result.listing],
            "symbols": result.symbols,
            "source_map": [[addr, line] for addr, line in sorted(result.source_map.items())],
            "size": len(result.image),
            "state": self.state(),
            "memory": self.memory() if ok else None,
        }

    def reset(self) -> dict:
        """Reload the program (restoring its data) and reset the registers."""
        self.cpu.load_program(self.image)
        return {"state": self.state(), "memory": self.memory()}

    def step(self, count: int = 1) -> dict:
        records = []
        for _ in range(count):
            rec = self.cpu.step()
            if rec is None:
                break
            records.append(record_json(rec))
            if rec.fault or rec.halted:
                break
        return {"records": records, "state": self.state()}

    def step_back(self, count: int = 1) -> dict:
        patch: dict[int, int] = {}
        undone = 0
        for _ in range(count):
            rec = self.cpu.step_back()
            if rec is None:
                break
            undone += 1
            for addr, old, _new in rec.mem_writes:
                patch[addr] = old  # oldest undo wins: applied last
        return {"undone": undone, "memory_patch": [[a, v] for a, v in patch.items()],
                "history_left": len(self.cpu.history), "state": self.state()}

    def run(self, max_steps: int, breakpoints: list[int], resume: bool = True) -> dict:
        first = self.cpu.steps
        result = self.cpu.run(max_steps=max_steps, breakpoints=breakpoints, resume=resume)
        new = [rec for rec in self.cpu.history if rec.index >= first]
        payload: dict = {"reason": result.reason.value, "steps": result.steps,
                         "records": [record_json(r) for r in new[-RUN_TAIL:]], "state": self.state()}
        if len(new) == result.steps:  # every record retained: a patch is enough
            patch: dict[int, int] = {}
            for rec in new:
                for addr, _old, value in rec.mem_writes:
                    patch[addr] = value
            payload["memory_patch"] = [[a, v] for a, v in patch.items()]
        else:
            payload["memory"] = self.memory()
        return payload
