"""Write every (source, dest, bus) transfer the emulator can emit to a JSON fixture.

The frontend test suite checks that the datapath diagram has a real route for
each one, so the animation can never silently miss a transfer.

    cd backend && .venv/bin/python scripts/dump_event_pairs.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cpu16 import CPU  # noqa: E402
from cpu16.assembler import assemble_or_raise  # noqa: E402

# Executes every opcode in every addressing mode, plus taken and not-taken branches.
PROGRAM = """
        MOV R1, #5
        MOV R2, R1
        MOV R4, #data
        LOAD R3, [data]
        LOAD R3, [R4]
        LOAD R3, [R4+1]
        STORE [data], R1
        STORE [R4], R1
        STORE [R4+1], R1
        PUSH R1
        POP R6
        ADD R1, R2
        ADD R1, #1
        SUB R1, #1
        MUL R1, #2
        DIV R1, #2
        AND R1, #0xFF
        OR  R1, R2
        XOR R1, R1
        NOT R1
        SHL R1, #1
        SHR R1, R2
        INC R1
        DEC R1
        CMP R1, R2
        JZ  next1
next1:  JNZ next2
next2:  JC  next3
next3:  JNC next4
next4:  JN  next5
next5:  JMP next6
next6:  MOV R5, #subr
        JMP R5
back:   CALL subr2
        MOV R5, #subr2
        CALL R5
        OUT R1
        NOP
        HALT
subr:   JMP back
subr2:  RET
data:   .word 1, 2
"""

cpu = CPU()
cpu.load_program(assemble_or_raise(PROGRAM).image)
cpu.run()
assert cpu.status.value == "HALTED", cpu.fault
pairs = sorted({(e.source.value, e.dest.value, e.bus.value) for r in cpu.history for e in r.events})
out = Path(__file__).resolve().parents[2] / "frontend" / "src" / "__fixtures__" / "event-pairs.json"
out.write_text(json.dumps([list(p) for p in pairs], indent=1) + "\n")
print(f"{len(pairs)} distinct transfers -> {out.name}")
