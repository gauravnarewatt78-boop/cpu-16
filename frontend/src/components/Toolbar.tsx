import { FORMATS, type Fmt } from "../format";
import type { CpuState, SampleProgram, StopReason } from "../types";
import type { RunSpeed } from "../useEmulator";
import { Segmented } from "./Panel";

const MEMORY_SIZES = [256, 1024, 4096, 16384, 65536];
const RUN_SPEEDS: { value: RunSpeed; label: string }[] = [
  { value: 1, label: "1 instr/s" },
  { value: 4, label: "4 instr/s" },
  { value: 20, label: "20 instr/s" },
  { value: "max", label: "Full speed" },
];

interface Props {
  state: CpuState | null;
  running: boolean;
  busy: boolean;
  dirty: boolean;
  lastStop: StopReason | null;
  fmt: Fmt;
  onFmt(f: Fmt): void;
  onAssemble(): void;
  onStep(): void;
  onStepBack(): void;
  runSpeed: RunSpeed;
  onRunSpeed(s: RunSpeed): void;
  examples: SampleProgram[];
  onExample(p: SampleProgram): void;
  onRun(): void;
  onPause(): void;
  onReset(): void;
  onMemorySize(words: number): void;
}

export function Toolbar(p: Props) {
  const status = p.running ? "RUNNING" : p.state?.status ?? "…";
  const canExec = !!p.state && p.state.status === "READY" && p.state.program_loaded && !p.busy;
  const canBack = !!p.state && p.state.steps > 0 && !p.busy && !p.running;
  return (
    <div className="toolbar">
      <div className="toolbar-group">
        <button className={`btn${p.dirty ? " primary" : ""}`} onClick={p.onAssemble} disabled={p.busy}
                title="Assemble and load the program (Ctrl/Cmd+Enter)">
          Assemble{p.dirty ? " *" : ""}
        </button>
        <select className="examples" value="" disabled={p.running || !p.examples.length} aria-label="Load a sample program"
                onChange={(e) => { const ex = p.examples.find((x) => x.id === e.target.value); if (ex) p.onExample(ex); }}>
          <option value="" disabled>Examples…</option>
          {p.examples.map((ex) => <option key={ex.id} value={ex.id} title={ex.summary}>{ex.title}</option>)}
        </select>
      </div>
      <div className="toolbar-group">
        <button className="btn" onClick={p.onStepBack} disabled={!canBack} title="Undo the last instruction (Shift+F10)">◀ Back</button>
        <button className="btn" onClick={p.onStep} disabled={!canExec} title="Execute one instruction (F10)">Step ▶</button>
        {p.running ? (
          <button className="btn warn" onClick={p.onPause} title="Pause execution">Pause</button>
        ) : (
          <button className="btn go" onClick={p.onRun} disabled={!canExec} title="Run until HALT, a fault or a breakpoint (F5)">Run</button>
        )}
        <select value={String(p.runSpeed)} aria-label="Run speed" disabled={p.running} title="Run speed. Slower speeds animate every instruction in the datapath."
                onChange={(e) => p.onRunSpeed(e.target.value === "max" ? "max" : (Number(e.target.value) as RunSpeed))}>
          {RUN_SPEEDS.map((r) => <option key={r.value} value={String(r.value)}>{r.label}</option>)}
        </select>
        <button className="btn" onClick={p.onReset} disabled={p.busy && !p.running}
                title="Reload the program and reset all registers">Reset</button>
      </div>
      <div className="toolbar-group status-group">
        <span className={`status status-${status.toLowerCase()}`}>{status}</span>
        {p.lastStop === "BREAKPOINT" && !p.running && <span className="status status-break">BREAKPOINT</span>}
        <span className="counter" title="Instructions executed">steps <b>{p.state?.steps ?? 0}</b></span>
        <span className="counter" title="Memory cycles (1 per word fetched + 1 per data access)">cycles <b>{p.state?.cycles ?? 0}</b></span>
      </div>
      <div className="toolbar-group right">
        <Segmented label="Number format" options={FORMATS} value={p.fmt} onChange={p.onFmt} />
        <label className="select-label">
          Memory
          <select value={p.state?.config.memory_size ?? 4096} disabled={p.busy}
                  onChange={(e) => p.onMemorySize(Number(e.target.value))}>
            {MEMORY_SIZES.map((n) => (
              <option key={n} value={n}>{n.toLocaleString()} words</option>
            ))}
          </select>
        </label>
      </div>
    </div>
  );
}
