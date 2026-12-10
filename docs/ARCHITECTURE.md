# CPU-16 — Processor Architecture & ISA Specification

**Status:** Implemented
**Version:** 1.0

CPU-16 is a 16-bit, word-addressed, load/store processor designed for teaching.
The opcode table, addressing modes and flag rules live in one place in the code
(`backend/cpu16/isa.py`); the assembler, decoder, emulator and UI all read from it.

---

## 1. Design summary

| Property | Choice | Why |
|---|---|---|
| Word size | 16 bits | As specified |
| Addressing | **Word-addressed** (each address holds one 16-bit word) | No byte-alignment rules, so memory views are easy to read |
| Address space | 16-bit, up to 65,536 words | Fits in one register |
| Memory size | Configurable: 256–65,536 words (default 4,096) | As specified |
| Architecture style | **Load/store** (only LOAD/STORE/PUSH/POP/CALL/RET touch memory) | Clean datapath; easy to see which stage uses memory |
| Instruction length | 1 word, or 2 words when an immediate/address follows | Simple decoding, full 16-bit constants |
| Endianness | Not applicable (word-addressed) | — |
| Memory model | Von Neumann (code and data share RAM) | Classic and easy to visualize |
| Exceptions | Precise: a faulting instruction changes nothing | Makes the debugger trustworthy |

---

## 2. Programmer-visible state

| Register | Width | Purpose | Reset value |
|---|---|---|---|
| R0–R7 | 16 | General purpose | 0x0000 |
| PC | 16 | Address of the next instruction word | 0x0000 |
| SP | 16 | Stack pointer (points at the top item) | `memory_size` (empty stack) |
| IR | 16 | The instruction word being executed | 0x0000 |
| FLAGS | 16 | Status register (below) | 0x0000 |

### FLAGS layout

```
bit:  15 ............ 4   3   2   1   0
      reserved (0)        V   N   C   Z
```

| Flag | Name | Set when |
|---|---|---|
| Z | Zero | Result is 0x0000 |
| C | Carry | Unsigned carry out of bit 15 (add), **borrow** (subtract/compare), last bit shifted out (shifts), or product > 0xFFFF (MUL) |
| N | Negative | Bit 15 of the result is 1 |
| V | Overflow | Signed (two's-complement) result is out of range |

### Internal (micro-architectural) registers, shown in the visualizer only

| Register | Purpose |
|---|---|
| MAR | Memory Address Register: the address on the address bus |
| MDR | Memory Data Register: the value on the data bus |
| EXT | Extension word (the immediate/address fetched after the instruction word) |
| ALU A / B | ALU inputs, shown in the datapath while an instruction executes |

---

## 3. Components and how they communicate

```
                ┌──────────────────────── CONTROL UNIT ────────────────────────┐
                │  sequencer (FETCH → DECODE → EXECUTE → MEMORY → WRITEBACK)  │
                │  ┌───────────────────┐                                       │
                │  │ INSTRUCTION       │  opcode/rd/rs/mode → control signals  │
                │  │ DECODER           │                                       │
                │  └───────────────────┘                                       │
                └──────┬───────────────┬────────────────┬───────────────┬──────┘
           control     │               │                │               │
                ┌──────▼─────┐   ┌─────▼──────┐   ┌─────▼─────┐   ┌─────▼──────┐
                │ PC / IR /  │   │ REGISTER   │   │   ALU     │   │  MEMORY    │
                │ SP / FLAGS │   │ FILE R0–R7 │──▶│ A op B    │   │  UNIT      │
                └──────┬─────┘   │ 2 read,    │──▶│ → result, │   │ MAR / MDR  │
                       │         │ 1 write    │◀──│   flags   │   │ RAM        │
                       │         └─────▲──────┘   └───────────┘   └─────▲──────┘
                       │               │                                 │
          ═════════════╧═══════════════╧══ ADDRESS BUS (16) ═════════════╧═════
          ═════════════════════════════════ DATA BUS (16) ═══════════════════════
```

- **Control unit.** Owns the cycle. It asks the decoder for control signals, then drives each stage.
- **Instruction decoder.** A pure function from IR to a `DecodedInstruction` (opcode, rd, rs, mode, length, and whether it is legal). It never touches state.
- **Register file.** 8×16-bit, with two read ports (A, B) and one write port. Writes happen only in WRITEBACK.
- **ALU.** A pure function `(op, a, b, flags_in) → (result, flags_out)`. Every flag rule lives here, which makes it easy to test exhaustively.
- **Memory unit.** Bounds-checked `read(addr)` / `write(addr, value)` through MAR/MDR. It records every access for the memory monitor's highlighting.

Every bus transfer emits an event, for example `{stage:"FETCH", from:"MEMORY", to:"IR", bus:"DATA", value:0x20A0}`.
**The visualizer animates only these events.** Because they come from the emulator, the animation always shows the real state, never a canned sequence.

---

## 4. Instruction cycle

| Stage | Micro-operations |
|---|---|
| **FETCH** | MAR ← PC; MDR ← MEM[MAR]; IR ← MDR; PC ← PC + 1 |
| **DECODE** | Split IR into fields; check legality; if the instruction is 2 words: MAR ← PC; EXT ← MEM[MAR]; PC ← PC + 1; read source registers |
| **EXECUTE** | ALU operation, effective-address calculation, or branch decision |
| **MEMORY** | LOAD/POP/RET read RAM; STORE/PUSH/CALL write RAM (skipped for other instructions) |
| **WRITEBACK** | Write the destination register, FLAGS, SP and PC (skipped when nothing changes) |

If any stage faults, the CPU enters `FAULT` state and all writes for that instruction are discarded. Execution is precise: PC still points at the faulting instruction.

Cycle cost (shown as a statistic): 1 per fetched word, plus 1 per data-memory access.

---

## 5. Instruction encoding

All instructions share one 16-bit format:

```
 15        10 9     7 6     4 3       0
┌────────────┬───────┬───────┬─────────┐
│  OPCODE(6) │ RD(3) │ RS(3) │ MODE(4) │   [+ optional 16-bit EXT word]
└────────────┴───────┴───────┴─────────┘
```

### Addressing modes (MODE field)

| MODE | Name | Syntax | Operand / effective address | Extra word |
|---|---|---|---|---|
| 0000 | Register | `R2` | value of Rs | no |
| 0001 | Immediate | `#42`, `#0x2A`, `#-5`, `label` | EXT | yes |
| 0010 | Direct | `[0x0100]`, `[label]` | MEM[EXT] | yes |
| 0011 | Register indirect | `[R2]` | MEM[Rs] | no |
| 0100 | Indexed | `[R2+4]`, `[R2+label]` | MEM[(Rs + EXT) mod 2¹⁶] | yes |
| 0101–1111 | *reserved* | — | → **ILLEGAL_INSTRUCTION** | — |

**Strict decoding:** any field an instruction doesn't use must be 0, or the decoder raises ILLEGAL_INSTRUCTION.
This catches corrupted memory, and execution running into data, before they cause silent garbage.

---

## 6. Instruction set

Operand order is **destination first** throughout (`ADD R1, R2` means R1 ← R1 + R2).
Flag columns: `*` = updated from the result, `0` = cleared, `–` = unchanged.

### Opcode map

| Opcode | Mnemonic | Opcode | Mnemonic | Opcode | Mnemonic | Opcode | Mnemonic |
|---|---|---|---|---|---|---|---|
| 0x00 | HALT | 0x08 | ADD | 0x10 | AND | 0x18 | JMP |
| 0x01 | NOP | 0x09 | SUB | 0x11 | OR | 0x19 | JZ |
| 0x02 | MOV | 0x0A | MUL | 0x12 | XOR | 0x1A | JNZ |
| 0x03 | LOAD | 0x0B | DIV | 0x13 | NOT | 0x1B | JC |
| 0x04 | STORE | 0x0C | INC | 0x14 | SHL | 0x1C | JNC *(extra)* |
| 0x05 | PUSH | 0x0D | DEC | 0x15 | SHR | 0x1D | JN *(extra)* |
| 0x06 | POP | 0x0E | CMP | | | 0x1E | CALL |
| 0x07 | *(reserved)* | 0x0F | *(reserved)* | | | 0x1F | RET |
| 0x20 | OUT *(extra)* | 0x21–0x3F | *(reserved → illegal)* | | | | |

**Opcode 0x00 is HALT on purpose.** Cleared memory is all zeros, so a program that runs past its end stops cleanly instead of sliding through thousands of NOPs.

### Data movement

| Instr | Syntax | Modes | Operation | Z C N V |
|---|---|---|---|---|
| MOV | `MOV Rd, src` | reg, imm | Rd ← src | – – – – |
| LOAD | `LOAD Rd, [ea]` | direct, indirect, indexed | Rd ← MEM[ea] | – – – – |
| STORE | `STORE [ea], Rd` | direct, indirect, indexed | MEM[ea] ← Rd *(the RD field holds the source register)* | – – – – |
| PUSH | `PUSH Rd` | — | SP ← SP − 1; MEM[SP] ← Rd | – – – – |
| POP | `POP Rd` | — | Rd ← MEM[SP]; SP ← SP + 1 | – – – – |

Data movement never changes flags, so you can load a value between a CMP and its branch.

### Arithmetic (`src` = register or immediate)

| Instr | Syntax | Operation | Z | C | N | V |
|---|---|---|---|---|---|---|
| ADD | `ADD Rd, src` | Rd ← Rd + src | * | carry out of bit 15 | * | (a,b same sign) ∧ (result sign ≠ a sign) |
| SUB | `SUB Rd, src` | Rd ← Rd − src | * | borrow: a < b (unsigned) | * | (a,b different signs) ∧ (result sign ≠ a sign) |
| CMP | `CMP Rd, src` | Rd − src, result discarded | * | as SUB | * | as SUB |
| MUL | `MUL Rd, src` | Rd ← low 16 bits of a × b (unsigned) | * | product > 0xFFFF | * | = C |
| DIV | `DIV Rd, src` | Rd ← ⌊a ÷ b⌋ (unsigned) | * | 0 | * | 0 |
| INC | `INC Rd` | Rd ← Rd + 1 | * | as ADD | * | as ADD |
| DEC | `DEC Rd` | Rd ← Rd − 1 | * | as SUB | * | as SUB |

- DIV by zero raises **DIVIDE_BY_ZERO**, and Rd is left unchanged.
- Borrow convention for C: after `CMP a, b`, **JC** means "a < b (unsigned)" and **JNC** means "a ≥ b".
- Signed tests use N and V. For example, signed a < b ⇔ N ≠ V after CMP.

### Logic and shifts

| Instr | Syntax | Operation | Z | C | N | V |
|---|---|---|---|---|---|---|
| AND / OR / XOR | `AND Rd, src` | bitwise | * | 0 | * | 0 |
| NOT | `NOT Rd` | Rd ← ~Rd | * | 0 | * | 0 |
| SHL | `SHL Rd, src` | Rd ← Rd << (src & 0xF) | * | last bit shifted out (0 if count is 0) | * | 0 |
| SHR | `SHR Rd, src` | Rd ← Rd >> (src & 0xF), logical | * | last bit shifted out (0 if count is 0) | * | 0 |

The assembler rejects immediate shift counts outside 0–15.

### Control flow (`target` = label/immediate, or a register for indirect jumps)

| Instr | Syntax | Taken when | Operation |
|---|---|---|---|
| JMP | `JMP target` | always | PC ← target |
| JZ | `JZ target` | Z = 1 | PC ← target |
| JNZ | `JNZ target` | Z = 0 | PC ← target |
| JC | `JC target` | C = 1 | PC ← target |
| JNC *(extra)* | `JNC target` | C = 0 | PC ← target |
| JN *(extra)* | `JN target` | N = 1 | PC ← target |
| CALL | `CALL target` | always | SP ← SP − 1; MEM[SP] ← PC (return address); PC ← target |
| RET | `RET` | always | PC ← MEM[SP]; SP ← SP + 1 |

None of these change flags.

### System

| Instr | Syntax | Operation |
|---|---|---|
| HALT | `HALT` | Stop; the CPU enters the HALTED state |
| NOP | `NOP` | No operation |
| OUT *(extra)* | `OUT Rd` | Append Rd's value to the emulator's output console (used by the calculator and Fibonacci demos) |

### Encoding examples (checked by script)

| Assembly | Word(s) | Binary (opcode·rd·rs·mode) |
|---|---|---|
| `ADD R1, R2` | `20A0` | `001000 001 010 0000` |
| `MOV R0, #5` | `0801 0005` | `000010 000 000 0001` |
| `CMP R5, #10` | `3A81 000A` | `001110 101 000 0001` |
| `LOAD R3, [0x0100]` | `0D82 0100` | `000011 011 000 0010` |
| `STORE [R2+3], R1` | `10A4 0003` | `000100 001 010 0100` |
| `PUSH R4` | `1600` | `000101 100 000 0000` |
| `JZ loop` | `6401 <addr>` | `011001 000 000 0001` |
| `RET` | `7C00` | `011111 000 000 0000` |
| `HALT` | `0000` | `000000 000 000 0000` |

---

## 7. Memory model

```
0x0000 ┌────────────────────────┐  ← PC on reset; programs load here (unless .org is used)
       │ code + data            │
       │                        │
       │ (free)                 │
       ├────────────────────────┤  ← stack_limit = memory_size − stack_size
       │ stack (grows ↓)        │
       └────────────────────────┘  ← SP on reset = memory_size (empty stack)
```

- **Default sizes:** memory 4,096 words, stack 256 words. Both are configurable.
- **Stack:** full-descending (SP points at the last item pushed).
  - Pushing when SP = stack_limit raises **STACK_OVERFLOW**.
  - Popping when SP = memory_size raises **STACK_UNDERFLOW**.
- **Bounds:** any read, write or fetch at address ≥ memory_size raises **MEMORY_FAULT**.
- **Memory monitor:** shows each word as hex / decimal (unsigned and signed) / binary.
  It highlights the last read in blue and the last write in orange, fading over a few steps, and marks the PC, SP and stack region.

### Fault codes

| Code | Cause |
|---|---|
| ILLEGAL_INSTRUCTION | Undefined opcode, a mode the opcode doesn't accept, or non-zero unused fields |
| MEMORY_FAULT | Address out of range (fetch, read or write) |
| DIVIDE_BY_ZERO | DIV with a zero divisor |
| STACK_OVERFLOW / STACK_UNDERFLOW | Stack-bounds violation |

A fault never crashes the emulator. It stops the CPU and the UI explains what happened, at which instruction and why.

---

## 8. Assembly language

```asm
; Sum 1..10 into R0
        .org 0x0000
start:  MOV  R0, #0          ; accumulator
        MOV  R1, #10         ; counter
loop:   ADD  R0, R1
        DEC  R1
        JNZ  loop
        STORE [result], R0
        HALT

result: .word 0
```

- Case-insensitive mnemonics and registers. Labels are case-sensitive and end with `:`. Comments start with `;`.
- Mnemonics and register names (in any case) are reserved and cannot be used as labels. For example `sub:` is rejected; use `subr:` instead.
- Number formats: `42`, `-5`, `0x2A`, `0b101010`, `'A'` (character).
- **Directives:**
  - `.org addr`: set the location counter
  - `.word v, v, …`: emit data words (labels allowed)
  - `.space n`: reserve n zero words
  - `.equ NAME, value`: define a named constant
- **Two-pass assembler.** Pass 1 builds the symbol table and sizes each instruction. Pass 2 encodes.
- **Errors** report line, column and message, and the assembler collects all of them rather than stopping at the first. Examples: unknown mnemonic, bad register, wrong operand count, mode not allowed, undefined or duplicate label, value out of range, overlapping `.org` regions.
- **Output:** machine words plus a listing (address · hex · binary · source line) and a source map that the debugger uses to highlight the current line.

---

## 9. Software architecture

```
backend/                        Python 3.11+; the engine uses only the standard library
  cpu16/
    isa.py          opcode table, modes, flag rules: the single source of truth
    alu.py          pure ALU function: execute(op, a, b) -> value + flags
    registers.py    R0-R7, PC, SP, IR, FLAGS, plus the MAR/MDR/EXT latches
    memory.py       bounds-checked word memory
    decoder.py      strict decoding and disassembly
    cpu.py          control unit: fetch, decode, execute, memory, writeback;
                    precise faults; run/breakpoints; step_back
    trace.py        BusEvent (one transfer) and StepRecord (one instruction)
    assembler.py    two-pass assembler, listing and source map
    faults.py       fault codes and exceptions
    formatting.py   hex/binary/flag helpers
  api/
    main.py         FastAPI routes (below); also serves the built UI
    session.py      one emulator per browser session
    explain.py      plain-English description of the next instruction
  programs/         the 7 sample programs (.asm) and their catalog
  scripts/          dump_event_pairs.py (fixture for the datapath tests)
  tests/            pytest suites
frontend/                       React + TypeScript + Vite, plain CSS
  src/
    useEmulator.ts  all server calls and emulator state (step, run, step back...)
    datapath.ts     datapath geometry, wire routing and per-micro-op snapshots
    usePlayer.ts    micro-operation animation clock
    components/     Editor, Toolbar, Datapath, Pipeline, InstructionPanel,
                    Registers, MemoryView, BottomPanels (listing/problems/history, console)
```

### HTTP API

| Method & path | Purpose |
|---|---|
| `GET /api/health`, `GET /api/isa` | Liveness; the instruction set as data |
| `GET /api/programs` | The sample programs |
| `POST /api/sessions` | New emulator (`memory_size`, `stack_size`) |
| `GET /api/sessions/{id}/state`, `/memory` | Current state; memory words |
| `POST /api/sessions/{id}/assemble` | Assemble and load source; returns listing, errors, source map |
| `POST /api/sessions/{id}/step` | Execute `count` instructions; returns their step records |
| `POST /api/sessions/{id}/step_back` | Undo `count` instructions; returns a memory patch |
| `POST /api/sessions/{id}/run` | Run up to `max_steps`, stopping at `breakpoints`, HALT or a fault |
| `POST /api/sessions/{id}/reset` | Reload the program and reset registers |
| `POST /api/sessions/{id}/config` | Change memory and stack size |

Every step record carries the bus events the instruction really produced, so the
animation never shows a transfer the emulator didn't make.

- **Execution history:** each step record keeps the old and new value of every register and memory word it changed.
  That drives the History panel and makes **step back** exact.
- **Run mode:** at 1, 4 or 20 instructions per second the UI steps one instruction at a time and animates each one.
  At full speed the server runs batches of 20,000 instructions until a breakpoint, HALT or fault.

---

## 10. Design decisions

1. Word-addressed memory (rather than byte-addressed).
2. Load/store design: arithmetic works on registers and immediates only, never directly on memory.
3. Opcode 0x00 = HALT.
4. Extras beyond the spec: **JNC**, **JN**, **OUT**, and a "step back" debugger button.
5. C after subtraction means borrow (x86-style), not ARM-style "not borrow".
6. MUL/DIV are unsigned only. Signed IMUL/IDIV could be added later.
