# CPU-16 demo video script

**Length:** about 5 minutes · **Format:** screen recording with voice-over

## Before you record

- Start the app with `bash run.sh` and open http://localhost:8000 in a browser window about **1600×1000**.
  The datapath needs the width; zoom the browser to 90% if it feels cramped.
- Hide bookmarks bars, notifications and other tabs.
- Reload the page so it opens fresh on the starter program (sum of 1..10).
- Set the datapath animation to **Normal** and keep **Animate** ticked.
- macOS: record with **Shift+Cmd+5** → "Record Selected Portion", with the microphone on under Options.
  Windows: **Win+G** (Xbox Game Bar), or OBS Studio on any platform.
- Do one practice run. Each scene below lists what to click and what to say; times are approximate.

---

## Scene 1: Introduction (0:00–0:25)

**Show:** the whole app, untouched.

> "This is CPU-16, a 16-bit processor I designed from scratch: its own instruction set,
> an assembler, an emulator, and a visual debugger that shows what happens inside the
> processor for every instruction."

**Point at each column as you name it:**

> "On the left, the assembly editor and the machine code. In the middle, a live diagram
> of the processor's datapath. On the right, the registers, memory and console."

## Scene 2: The architecture (0:25–0:55)

**Hover over** the register file, the ALU, the control unit, MAR/MDR and memory in the datapath.

> "It has eight general registers, a program counter, a stack pointer, an instruction
> register and a flags register with zero, carry, negative and overflow. Memory is reached
> only through the address and data registers, MAR and MDR, so you can see every memory
> access on the address and data buses."

**Click** the **Machine code** tab and point at a row's binary column.

> "Every instruction is one 16-bit word: a 6-bit opcode, two register fields and an
> addressing mode, plus an optional second word for constants and addresses."

## Scene 3: One instruction, step by step (0:55–2:00)

**Press Step** (or F10) once. Let the animation play through.

> "When I step, the datapath replays exactly what the emulator did. Fetch: the PC goes to
> the address register, the instruction comes back on the data bus into the instruction
> register, and the PC moves on. Decode: the decoder splits the word into its fields.
> This one has an immediate, so the next word is fetched too."

**Press Step** two more times, until the ADD instruction (`ADD R0, R1`) has run.
**Click ⟲ (replay)**, then **pause** (❚❚) when the ALU is active.

> "Here's an ADD. Both registers go into the ALU, it adds them, and the result is written
> back to R0. Notice the register file doesn't change until the writeback arrives."

**Use ◀ and ▶|** to move one micro-operation back and forward.

> "I can move one micro-operation at a time in either direction. The caption describes each one,
> and the stage strip above shows which stages this instruction used. ADD skips the memory stage."

**Point at** the Instruction panel.

> "Underneath, the next instruction is decoded field by field, with a plain-English explanation
> using the live values."

## Scene 4: Running, breakpoints and step back (2:00–3:10)

**Choose Examples… → Bubble sort.**

> "Let's try something bigger: a bubble sort over eight numbers in memory."

**Click line 14** (`STORE [R1], R4`, the swap) in the gutter. A red dot appears.

> "I'll set a breakpoint on the swap."

**Set run speed to Full speed and press Run.**

> "Run stops right before the first swap. 42 and 7 are out of order."

**Point at** R3 and R4 in Registers and the highlighted cells in Memory.

**Press ◀ Back** three times.

> "Step back is an exact undo: registers, memory, output, even a halt or a crash.
> Every executed instruction is in the History tab, and I can rewind to any of them."

**Click the History tab**, then press **⟲** on one of the rows.

**Click the red dot again** to remove the breakpoint. **Set speed to 4 instr/s and press Run.**

> "At slower speeds it animates every instruction as it runs, so you can watch the loop work."

Let it run for 5–6 seconds, then **switch to Full speed**: **Pause**, change the speed, **Run**.

> "At full speed it finishes instantly. The console shows the sorted list."

**Point at** the Console (1, 7, 15, 23, 42, 64, 99, 300) and the sorted words in Memory.

## Scene 5: The stack and recursion (3:10–3:50)

**Choose Examples… → Stack operations.** Press **Step** about 12 times, slowly.

> "Here, each PUSH moves the stack pointer down and writes to the top of memory. You can see
> the stack region filling up."

**Press Run.**

> "The second half computes five factorial recursively. Each call pushes a return address.
> The answer, 120, is in the console."

## Scene 6: Errors and faults (3:50–4:30)

**In the editor, change** one instruction to something invalid, e.g. type `MOVE` instead of `MOV`,
and **press Assemble** (Ctrl/Cmd+Enter).

> "The assembler reports every error with its line and column. Clicking one jumps to it."

**Click the error** in the Problems tab. **Fix it** and assemble again.

**Replace the program** with:

```asm
        MOV R1, #10
        DIV R1, #0
        HALT
```

**Assemble and press Run.**

> "Run-time errors are faults: here a divide by zero. The faulting instruction changes nothing,
> so the registers show exactly the state that caused it. And step back works here too."

**Press ◀ Back** once to show the status return to READY.

## Scene 7: Wrap-up (4:30–5:00)

**Show** the Examples menu briefly, then the whole app.

> "There are seven sample programs, from arithmetic and flags to sorting, recursion and a small
> calculator. The emulator is written in Python with over seven hundred automated tests, and the
> interface is React and TypeScript. Thanks for watching."

---

## Tips

- Speak a little slower than feels natural, and pause after each click so viewers can follow.
- If the animation feels too quick on screen, switch it to **Slow** before Scene 3.
- Record scenes separately if it's easier, and join them in iMovie, Clipchamp or DaVinci Resolve.
- Export at 1080p. 30 fps is plenty.
