import { useEffect, useState } from "react";
import { fmt, hex, signed, type Fmt } from "../format";
import type { AsmError, AssembleResponse, CpuState, StepRecord } from "../types";
import { Panel, Tabs } from "./Panel";

interface ProgramInfoProps {
  errors: AsmError[];
  program: AssembleResponse | null;
  state: CpuState | null;
  onJump(line: number): void;
  history: StepRecord[];
  /** Undo instructions until the one with this index is the next to run. */
  onRewind(index: number): void;
  canRewind: boolean;
}

type InfoTab = "problems" | "listing" | "history";
const HISTORY_ROWS = 300;

/** Assembler problems and the machine-code listing, under the editor. */
export function ProgramInfo({ errors, program, state, onJump, history, onRewind, canRewind }: ProgramInfoProps) {
  const [tab, setTab] = useState<InfoTab>("listing");
  // Jump to the problems tab whenever an assembly produces errors; the user can still switch back.
  useEffect(() => {
    setTab(errors.length ? "problems" : "listing");
  }, [errors]);
  const active = tab;
  const pc = state?.registers.PC;
  return (
    <Panel
      className="info-panel"
      title={
        <Tabs<InfoTab>
          active={active}
          onChange={setTab}
          tabs={[
            { id: "listing", label: <>Machine code{program ? <span className="count">{program.size} words</span> : null}</> },
            { id: "problems", label: <>Problems<span className={`count${errors.length ? " bad" : ""}`}>{errors.length}</span></> },
            { id: "history", label: <>History<span className="count">{state?.steps ?? 0}</span></> },
          ]}
        />
      }
    >
      {active === "history" ? (
        <HistoryList history={history} state={state} onRewind={onRewind} canRewind={canRewind} onJump={onJump} program={program} />
      ) : active === "problems" ? (
        errors.length === 0 ? <p className="muted pad">No problems. The program assembled cleanly.</p> : (
          <ul className="problems">
            {errors.map((e, i) => (
              <li key={i}>
                <button onClick={() => onJump(e.line)}>
                  <span className="loc">{e.line}:{e.column}</span> {e.message}
                </button>
              </li>
            ))}
          </ul>
        )
      ) : !program ? <p className="muted pad">Assemble to see the machine code.</p> : (
        <div className="listing-wrap">
          {errors.length > 0 && <p className="stale">Showing the last program that assembled. Fix the problems to update it.</p>}
          <table className="listing">
            <thead><tr><th>Addr</th><th>Machine code</th><th>Binary (first word)</th><th>Source</th></tr></thead>
            <tbody>
              {program.listing.filter((e) => e.words.length || e.address !== null).map((e, i) => (
                <tr key={i} className={e.address === pc && e.words.length ? "cur" : ""} onClick={() => onJump(e.line)}>
                  <td><code>{e.address === null ? "" : hex(e.address)}</code></td>
                  <td><code>{e.words.slice(0, 4).map((w) => hex(w).slice(2)).join(" ")}{e.words.length > 4 ? " …" : ""}</code></td>
                  <td><code className="bits">{e.words.length ? e.words[0].toString(2).padStart(16, "0").replace(/^(.{6})(.{3})(.{3})(.{4})$/, "$1 $2 $3 $4") : ""}</code></td>
                  <td><code className="src">{e.source.trim()}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

export function Console({ output, fmt: f }: { output: number[]; fmt: Fmt }) {
  return (
    <Panel title={<>Console <span className="count">{output.length}</span></>} className="console-panel">
      {output.length === 0 ? (
        <p className="muted pad">Values written with <code>OUT Rd</code> appear here.</p>
      ) : (
        <ol className="console">
          {output.map((v, i) => (
            <li key={i}>
              <span className="console-val">{fmt(v, f)}</span>
              <span className="muted">{f === "hex" ? signed(v) : hex(v)}</span>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

/** What an instruction changed, in a few words. */
function effects(r: StepRecord): string {
  const parts: string[] = [];
  for (const [name, [, v]] of Object.entries(r.reg_changes)) {
    if (name === "PC" || name === "IR") continue;
    parts.push(name === "FLAGS" ? `F=${["Z", "C", "N", "V"].filter((_, i) => (v >> i) & 1).join("") || "-"}` : `${name}=${hex(v)}`);
  }
  for (const [a, , v] of r.mem_writes) parts.push(`[${hex(a)}]=${hex(v)}`);
  for (const v of r.output) parts.push(`out ${v}`);
  if (r.fault) parts.push(String(r.fault.code));
  if (r.halted) parts.push("halt");
  return parts.join("  ");
}

interface HistoryProps {
  history: StepRecord[];
  state: CpuState | null;
  program: AssembleResponse | null;
  onRewind(index: number): void;
  canRewind: boolean;
  onJump(line: number): void;
}

/** Executed instructions, newest first. Clicking "rewind" undoes back to just before that instruction. */
function HistoryList({ history, state, program, onRewind, canRewind, onJump }: HistoryProps) {
  if (!history.length) {
    return <p className="muted pad">Executed instructions appear here, newest first. Rewind to any of them to run it again.</p>;
  }
  const lineOf = new Map(program?.source_map ?? []);
  const rows = history.slice(-HISTORY_ROWS).reverse();
  const hidden = (state?.steps ?? history.length) - rows.length;
  return (
    <div className="listing-wrap">
      <table className="listing history">
        <thead><tr><th>#</th><th>Addr</th><th>Instruction</th><th>Effect</th><th /></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.index} className={r.fault ? "fault" : ""} onClick={() => { const l = lineOf.get(r.pc); if (l) onJump(l); }}>
              <td className="muted">{r.index + 1}</td>
              <td><code>{hex(r.pc)}</code></td>
              <td><code className="src">{r.text || "illegal"}</code></td>
              <td><code className="effect">{effects(r)}</code></td>
              <td>
                <button className="btn tiny" disabled={!canRewind} title={`Undo ${(state?.steps ?? 0) - r.index} instruction(s) so this one runs next`}
                        onClick={(e) => { e.stopPropagation(); onRewind(r.index); }}>
                  ⟲
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {hidden > 0 && <p className="muted pad">{hidden.toLocaleString()} earlier instruction{hidden === 1 ? "" : "s"} not shown{state && state.steps > history.length ? " (a fast run keeps only its last 100 in this list)" : ""}.</p>}
    </div>
  );
}
