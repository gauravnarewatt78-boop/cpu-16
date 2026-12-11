import { hex } from "../format";
import type { CpuState, Stage, StepRecord } from "../types";
import { Panel } from "./Panel";

const STAGES: Stage[] = ["FETCH", "DECODE", "EXECUTE", "MEMORY", "WRITEBACK"];
const MODE_LABEL = ["register", "immediate", "direct", "indirect", "indexed"];

interface Props {
  state: CpuState | null;
  last: StepRecord | null;
}

function Encoding({ binary, fields, mnemonic }: { binary: string; fields: NonNullable<CpuState["next"]["fields"]>; mnemonic?: string }) {
  const parts = [
    { name: "opcode", bits: binary.slice(0, 6), value: `${hex(fields.opcode, 2)}${mnemonic ? " " + mnemonic : ""}` },
    { name: "rd", bits: binary.slice(6, 9), value: `R${fields.rd}` },
    { name: "rs", bits: binary.slice(9, 12), value: `R${fields.rs}` },
    { name: "mode", bits: binary.slice(12), value: MODE_LABEL[fields.mode] ?? `reserved (${fields.mode})` },
  ];
  return (
    <div className="encoding" aria-label="Instruction encoding">
      {parts.map((p) => (
        <div key={p.name} className={`enc enc-${p.name}`}>
          <code className="enc-bits">{p.bits}</code>
          <span className="enc-name">{p.name}</span>
          <span className="enc-val">{p.value}</span>
        </div>
      ))}
    </div>
  );
}

export function InstructionPanel({ state, last }: Props) {
  const next = state?.next;
  const stopped = state && state.status !== "READY";

  return (
    <Panel title="Instruction" className="instr-panel">
      {!state ? <p className="muted">Connecting…</p> : (
        <>
          <div className="instr-section">
            <div className="instr-kicker">
              {stopped ? "Processor stopped" : <>Next instruction · <code>{hex(next!.address)}</code>{next!.line ? ` · line ${next!.line}` : ""}</>}
            </div>
            {stopped ? (
              <p className={state.status === "FAULTED" ? "fault-text" : "muted"}>
                {state.status === "HALTED" ? "HALT executed. Press Reset to run the program again." : state.fault?.message}
              </p>
            ) : !state.program_loaded ? (
              <p className="muted">Assemble a program to begin.</p>
            ) : next!.valid ? (
              <>
                <div className="instr-text">{next!.text}</div>
                <Encoding binary={next!.binary!} fields={next!.fields!} mnemonic={next!.mnemonic} />
                {next!.ext !== null && next!.ext !== undefined && (
                  <div className="ext-word">
                    + extension word <code>{hex(next!.ext)}</code> <span className="muted">({next!.ext}) · {next!.mode_name} operand</span>
                  </div>
                )}
                <dl className="instr-facts">
                  <dt>What it does</dt><dd>{next!.summary}</dd>
                  <dt>Operation</dt><dd><code>{next!.operation}</code></dd>
                  <dt>Right now</dt><dd className="detail">{next!.detail}</dd>
                  <dt>Flags</dt>
                  <dd>{next!.flags_affected ? next!.flags_affected.split("").map((f) => <span key={f} className="chip">{f}</span>) : <span className="muted">unchanged</span>}</dd>
                </dl>
              </>
            ) : (
              <div className="fault-text">
                <code>{next!.word !== undefined ? hex(next!.word) : ""}</code> is not a valid instruction: {next!.error}
              </div>
            )}
          </div>

          <div className="instr-section">
            <div className="instr-kicker">Last executed{last ? <> · <code>{hex(last.pc)}</code> · {last.cycles} cycle{last.cycles === 1 ? "" : "s"}</> : ""}</div>
            {!last ? <p className="muted">Nothing executed yet. Press Step.</p> : (
              <>
                <div className="instr-text small">{last.text || <span className="fault-text">illegal instruction</span>}</div>
                <ol className="microops">
                  {STAGES.map((stage) => {
                    const evs = last.events.filter((e) => e.stage === stage);
                    return (
                      <li key={stage} className={`stage stage-${stage.toLowerCase()}${evs.length ? "" : " idle"}`}>
                        <span className="stage-name">{stage}</span>
                        <span className="stage-ops">
                          {evs.length ? evs.map((e, i) => <code key={i}>{e.label}</code>) : <span className="muted">—</span>}
                        </span>
                      </li>
                    );
                  })}
                </ol>
                {last.fault && <p className="fault-text">{last.fault.code}: {last.fault.message}</p>}
              </>
            )}
          </div>
        </>
      )}
    </Panel>
  );
}
