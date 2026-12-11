import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { Console, ProgramInfo } from "./components/BottomPanels";
import { Datapath, type Speed } from "./components/Datapath";
import { Editor, type EditorHandle } from "./components/Editor";
import { InstructionPanel } from "./components/InstructionPanel";
import { MemoryView } from "./components/MemoryView";
import { Panel } from "./components/Panel";
import { Registers } from "./components/Registers";
import { Toolbar } from "./components/Toolbar";
import type { Fmt } from "./format";
import type { SampleProgram } from "./types";
import { useEmulator, type RunSpeed } from "./useEmulator";

const STARTER = `; Sum the numbers 1..10 and print the result.
; Press Step to execute one instruction at a time, or Run.

        MOV  R0, #0          ; R0 = running total
        MOV  R1, #10         ; R1 = counter
loop:   ADD  R0, R1          ; total += counter
        DEC  R1              ; counter -= 1 (sets Z when it reaches 0)
        JNZ  loop            ; repeat while counter != 0
        STORE [result], R0   ; save the total to memory
        OUT  R0              ; print it
        HALT

result: .word 0
`;

export default function App() {
  const [source, setSource] = useState(STARTER);
  const [assembledSource, setAssembledSource] = useState(STARTER);
  const [fmt, setFmt] = useState<Fmt>("hex");
  const [animate, setAnimate] = useState(true);
  const [speed, setSpeed] = useState<Speed>("normal");
  const [runSpeed, setRunSpeed] = useState<RunSpeed>("max");
  const [breakpoints, setBreakpoints] = useState<Set<number>>(new Set()); // source lines
  const [examples, setExamples] = useState<SampleProgram[]>([]);
  const emu = useEmulator(STARTER);
  const editor = useRef<EditorHandle>(null);

  useEffect(() => {
    api.programs().then(setExamples).catch(() => setExamples([]));
  }, []);

  // Breakpoints are set on source lines; the CPU needs addresses.
  const lineToAddr = useMemo(() => {
    const m = new Map<number, number>();
    // Only instruction lines: a breakpoint on a .word/.space line would never be reached.
    const dataLines = new Set(
      (emu.program?.listing ?? []).filter((e) => /^\s*(?:[A-Za-z_.][\w.]*:\s*)?\./.test(e.source)).map((e) => e.line),
    );
    for (const [addr, line] of emu.program?.source_map ?? []) if (!m.has(line) && !dataLines.has(line)) m.set(line, addr);
    return m;
  }, [emu.program]);
  const breakable = useMemo(() => new Set(lineToAddr.keys()), [lineToAddr]);
  // Drop breakpoints on lines that no longer hold an instruction after re-assembling.
  useEffect(() => {
    setBreakpoints((prev) => {
      const next = new Set([...prev].filter((l) => lineToAddr.has(l)));
      return next.size === prev.size ? prev : next;
    });
  }, [lineToAddr]);
  const bpAddresses = useMemo(
    () => [...breakpoints].map((l) => lineToAddr.get(l)).filter((a): a is number => a !== undefined),
    [breakpoints, lineToAddr],
  );
  const toggleBreakpoint = useCallback((line: number) => {
    setBreakpoints((prev) => {
      const next = new Set(prev);
      if (next.has(line)) next.delete(line);
      else next.add(line);
      return next;
    });
  }, []);

  const run = useCallback(() => void emu.run(bpAddresses, runSpeed), [emu, bpAddresses, runSpeed]);
  const stepBack = useCallback(() => void emu.stepBack(1), [emu]);

  const loadExample = useCallback((ex: SampleProgram) => {
    const edited = source !== assembledSource || ![STARTER, ...examples.map((e) => e.source)].includes(source);
    if (edited && !window.confirm(`Replace the program in the editor with "${ex.title}"? Your changes will be lost.`)) return;
    setSource(ex.source);
    setAssembledSource(ex.source);
    setBreakpoints(new Set());
    void emu.assemble(ex.source);
  }, [emu, source, assembledSource, examples]);

  const dirty = source !== assembledSource;
  const { state } = emu;

  const assemble = useCallback(() => {
    setAssembledSource(source);
    void emu.assemble(source);
  }, [emu, source]);

  // Keyboard shortcuts: F10 step, Shift+F10 step back, F5 run/pause.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "F10") {
        e.preventDefault();
        if (emu.running || emu.busy) return;
        if (e.shiftKey) stepBack();
        else void emu.step();
      } else if (e.key === "F5") {
        e.preventDefault();
        if (emu.running) emu.pause();
        else run();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [emu, run, stepBack]);

  // Highlight the line about to execute, or the line that faulted (PC stays on it).
  const currentLine = state && state.status !== "HALTED" && !dirty ? state.line : null;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden>▣</span>
          <div>
            <h1>CPU-16</h1>
            <p>16-bit processor simulator</p>
          </div>
        </div>
        <Toolbar
          state={state}
          running={emu.running}
          busy={emu.busy}
          dirty={dirty}
          lastStop={emu.lastStop}
          fmt={fmt}
          onFmt={setFmt}
          onAssemble={assemble}
          onStep={() => void emu.step()}
          onStepBack={stepBack}
          runSpeed={runSpeed}
          onRunSpeed={setRunSpeed}
          examples={examples}
          onExample={loadExample}
          onRun={run}
          onPause={emu.pause}
          onReset={() => void emu.reset()}
          onMemorySize={(n) => void emu.configure(n, Math.min(256, n / 4))}
        />
      </header>

      {emu.error && <div className="banner error" role="alert">{emu.error}</div>}
      {state?.status === "FAULTED" && state.fault && (
        <div className="banner fault" role="alert">
          <b>{state.fault.code}</b> at {`0x${state.registers.PC.toString(16).toUpperCase().padStart(4, "0")}`}: {state.fault.message}
          <span className="muted"> · Registers and memory show the state just before the faulting instruction.</span>
        </div>
      )}
      {dirty && state?.program_loaded && (
        <div className="banner info">The editor has changes that are not loaded yet. Press <b>Assemble</b> (Ctrl/Cmd+Enter) to load them.</div>
      )}

      <main className="layout">
        <div className="col col-left">
          <Panel title="Program" className="editor-panel">
            <Editor ref={editor} value={source} onChange={setSource} onSubmit={assemble}
                    errors={emu.errors} currentLine={currentLine}
                    breakpoints={breakpoints} breakable={dirty ? undefined : breakable} onToggleBreakpoint={toggleBreakpoint} />
          </Panel>
          <ProgramInfo errors={emu.errors} program={emu.program} state={state}
                       onJump={(line) => editor.current?.goToLine(line)}
                       history={emu.history} canRewind={!emu.running && !emu.busy}
                       onRewind={(index) => void emu.stepBack((state?.steps ?? 0) - index)} />
        </div>
        <div className="col col-center">
          <Datapath state={state} record={emu.lastRecord} history={emu.history} memory={emu.memory}
                    running={emu.running && runSpeed === "max"}
                    runInterval={emu.running && runSpeed !== "max" ? 1000 / runSpeed : null} animate={animate} onAnimate={setAnimate} speed={speed} onSpeed={setSpeed} />
          <InstructionPanel state={state} last={emu.lastRecord} />
        </div>
        <div className="col col-right">
          <Registers state={state} last={emu.lastRecord} fmt={fmt} />
          <MemoryView memory={emu.memory} state={state} access={emu.access} fmt={fmt} />
          <Console output={state?.output ?? []} fmt={fmt} />
        </div>
      </main>
    </div>
  );
}
