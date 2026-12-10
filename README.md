# CPU-16: a custom CPU emulator and architecture visualizer

CPU-16 is a 16-bit processor designed from scratch, with its own instruction set,
an assembler, an emulator and a browser-based visual debugger.
Write a program in CPU-16 assembly, then watch every instruction move through the
processor: values travelling over the buses, the control unit stepping through
fetch, decode, execute, memory and writeback, and registers and memory changing
as each transfer arrives.

It is built for learning how a processor actually works, one micro-operation at a time.

**[How I developed it, and the challenges along the way](docs/DEVELOPMENT.md)**

## Quick start

You need **Python 3.11+** and **Node.js 20+** (see [docs/INSTALL.md](docs/INSTALL.md) for help installing them).

```bash
bash run.sh
```

The first run creates a Python virtual environment, installs the packages, builds
the user interface, and opens **http://localhost:8000**. After that it starts in a
second or two.

Other modes:

```bash
bash run.sh --dev
```

```bash
bash run.sh --test
```

`--dev` starts a hot-reloading development setup (UI on http://localhost:5173), and
`--test` runs every backend and frontend test.

## What's inside

### The processor
- **16-bit word-addressed load/store architecture.** Eight general registers (R0–R7),
  PC, SP, IR and a FLAGS register (Zero, Carry, Negative, Overflow).
- **29 instructions**: data movement (MOV, LOAD, STORE, PUSH, POP), arithmetic (ADD, SUB, MUL, DIV,
  INC, DEC, CMP), logic and shifts (AND, OR, XOR, NOT, SHL, SHR), control flow (JMP, JZ, JNZ, JC, JNC,
  JN, CALL, RET) and system (HALT, NOP, OUT).
- **5 addressing modes**: register, immediate, direct `[addr]`, indirect `[Rn]`, indexed `[Rn+k]`.
- **Configurable memory** (256–65,536 words) with a full-descending stack and overflow/underflow detection.
- **Precise faults**: illegal instruction, memory out of range, divide by zero, stack overflow and
  underflow. A faulting instruction changes nothing, so you can inspect exactly what went wrong.

The full specification (encodings, flag rules, memory map) is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### The assembler
- Two-pass, with labels, `.org`, `.word`, `.space`, `.equ`, and expressions like `#LEN-1` or `[R1+2]`.
- Decimal, hex (`0x2A`), binary (`0b1010`) and character (`'A'`) literals.
- Reports **every** error with its line and column; click an error to jump to it.
- Shows the machine-code listing (address, hex words, binary fields, source).

### The visual debugger
| Panel | What it shows |
|---|---|
| **Datapath** | Animated diagram of the registers, ALU, control unit, decoder, MAR/MDR, memory and buses. Each transfer lights up its wire in the stage's colour and carries the real value. Play, pause, replay or step through micro-operations one at a time, at three speeds. |
| **Instruction cycle** | Which of the five stages the current instruction used, and a timeline of recent instructions. |
| **Instruction** | The next instruction decoded field by field (opcode, registers, mode, extension word), what it does in plain English with the live values, and the micro-operations of the last one. |
| **Registers** | All registers with their previous values, flags that just changed, and the internal latches. |
| **Memory** | Every word, colour-coded for program, stack, PC, SP, recent reads and writes; in hex, decimal, signed or binary. |
| **Console** | Values printed with `OUT`. |
| **History** | Every executed instruction and what it changed; rewind to any of them. |

Debugger controls: **Step** (F10), **Step back** (Shift+F10, an exact undo, even of a HALT or a fault),
**Run / Pause** (F5) at 1, 4 or 20 instructions per second (animated) or full speed,
**breakpoints** (click a line number), and **Reset**.

### Sample programs
Pick one from the **Examples…** menu:

1. **Addition & subtraction**: how each flag gets set, plus 32-bit addition using the carry
2. **Multiplication by repeated addition**: checked against the `MUL` instruction
3. **Fibonacci sequence**: printed, and stored as an array in memory
4. **Bubble sort**: indexed addressing and nested loops
5. **Loops & conditional branching**: classifies signed numbers with `JZ`/`JN`/`JNZ`
6. **Stack operations**: reverses an array with PUSH/POP, and computes 5! recursively
7. **Calculator**: dispatches on an operation code to subroutines, with divide-by-zero handling

The source files are in [backend/programs/](backend/programs/).

## A tiny example

```asm
; Sum the numbers 1..10 and print the result.
        MOV  R0, #0          ; R0 = running total
        MOV  R1, #10         ; R1 = counter
loop:   ADD  R0, R1          ; total += counter
        DEC  R1              ; sets Z when the counter reaches 0
        JNZ  loop
        OUT  R0              ; prints 55
        HALT
```

## Project layout

```
backend/     Python: the emulator (cpu16/), HTTP API (api/), sample programs, tests
frontend/    React + TypeScript user interface (Vite)
docs/        ARCHITECTURE.md (the CPU spec), INSTALL.md, DEVELOPMENT.md, DEMO_SCRIPT.md
run.sh       set up and start everything
```

## Testing

```bash
bash run.sh --test
```

- **Backend (pytest, 710 tests):** every instruction and addressing mode, all flag rules
  (the ALU is checked against a reference model on thousands of random inputs), decoding of all
  65,536 possible instruction words, the assembler and its error messages, faults, the stack,
  breakpoints, step back (undoing every step of every sample program restores the exact prior state),
  the sample programs' output, and the HTTP API.
- **Frontend (vitest):** the datapath diagram has a real wire for every transfer the emulator
  can produce (from a fixture generated by the emulator), animation snapshots match the
  emulator's state, and syntax highlighting.

## Performance

The engine runs about 130,000 instructions per second in pure Python, while recording
the full micro-operation trace for every instruction. A full-speed run is sent in
batches of 20,000 instructions (about 0.2 s each), so Pause responds immediately.

## Technology

Python 3.11+ and FastAPI for the emulator and API. React 19, TypeScript and Vite for the
interface, with hand-written SVG and CSS; no UI or charting libraries.
