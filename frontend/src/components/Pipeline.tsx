import { hex } from "../format";
import type { Stage, StepRecord } from "../types";

const STAGES: Stage[] = ["FETCH", "DECODE", "EXECUTE", "MEMORY", "WRITEBACK"];
const RECENT = 5;

interface Props {
  record: StepRecord | null;
  history: StepRecord[];
  activeStage: Stage | null;
}

const used = (r: StepRecord, s: Stage) => r.events.filter((e) => e.stage === s).length;

/**
 * The five stages of the instruction cycle. CPU-16 is not pipelined: one
 * instruction passes through all of its stages before the next is fetched,
 * so the timeline below shows each instruction on its own row.
 */
export function Pipeline({ record, history, activeStage }: Props) {
  const recent = history.slice(-RECENT);
  return (
    <div className="pipeline">
      <ol className="pipe-strip" aria-label="Instruction cycle stages">
        {STAGES.map((s, i) => {
          const n = record ? used(record, s) : 0;
          const state = activeStage === s ? " active" : n === 0 ? " skipped" : "";
          return (
            <li key={s} className={`pipe-stage stage-${s.toLowerCase()}${state}`}>
              <span className="pipe-name">{s}</span>
              <span className="pipe-count">{record ? (n ? `${n} µop${n > 1 ? "s" : ""}` : "skipped") : ""}</span>
              {i < STAGES.length - 1 && <span className="pipe-arrow" aria-hidden>›</span>}
            </li>
          );
        })}
      </ol>
      {recent.length > 0 && (
        <table className="pipe-timeline" aria-label="Recent instructions and the stages each used">
          <tbody>
            {recent.map((r) => (
              <tr key={r.index} className={r === record ? "cur" : ""}>
                <td className="pipe-addr"><code>{hex(r.pc)}</code></td>
                <td className="pipe-text"><code>{r.text || "illegal"}</code></td>
                {STAGES.map((s) => (
                  <td key={s} className={`pipe-cell stage-${s.toLowerCase()}${used(r, s) ? " on" : ""}`} title={`${s}: ${used(r, s)} micro-ops`} />
                ))}
                <td className="pipe-cycles">{r.cycles}c</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
