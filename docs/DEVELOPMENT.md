# How I developed CPU-16

## Steps

1. **Designed the processor.** I settled the registers, instruction format, memory model and flag rules before any code.
2. **Built the engine in Python.** ALU, registers, memory, decoder and control unit, with tests for each.
3. **Added an assembler.** Two passes, so labels can be used before they are defined.
4. **Connected a web interface.** FastAPI runs the emulator, and React shows the registers, memory and code.
5. **Animated the datapath.** Each instruction's real transfers move across a diagram of the CPU.
6. **Finished the debugger.** Breakpoints, step back, history, run speeds and seven sample programs.

## Challenges and how I solved them

- **Crashes left the CPU half-updated.** An instruction could fail partway through.
  I held its register and memory changes back until it finished, so a failed instruction doesn't alter them.
- **Breakpoints could be skipped.** Fast runs happen in batches, and a breakpoint landing exactly between two batches was missed.
  I made later batches check their first instruction too, and added a test for it.
- **Keeping the animation honest.** A diagram can easily show something the CPU never did.
  I drew it only from transfers the emulator records, and a test checks that all 32 kinds have a wire.
- **Undoing an instruction exactly.** Step back had to restore memory, flags, output and even a crash.
  I stored the old values with each step, then tested it by undoing every step of all seven programs.
- **Recording everything was slow.** Logging each transfer was the biggest cost.
  Switching to a lighter record type made the emulator about 26% faster.

## What I learned

The small details, like flags, batch edges and failed instructions, took more care than the instructions themselves.
Testing each part before building on it made those problems much easier to find.
