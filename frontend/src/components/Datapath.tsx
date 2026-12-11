import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  BOX, CTL_Y, INT_Y, LEFT_LANE, MEM_X, RIGHT_LANE, VIEW, pointAt, registerIn, route, snapshotAt, stub, toPath,
  type UnitId,
} from "../datapath";
import { hex } from "../format";
import type { CpuState, Stage, StepRecord } from "../types";
import { usePlayer } from "../usePlayer";
import { Panel, Segmented } from "./Panel";
import { Pipeline } from "./Pipeline";

export type Speed = "slow" | "normal" | "fast";
export const SPEED_MS: Record<Speed, number> = { slow: 700, normal: 300, fast: 110 };
const SPEEDS: { id: Speed; label: string }[] = [
  { id: "slow", label: "Slow" },
  { id: "normal", label: "Normal" },
  { id: "fast", label: "Fast" },
];

interface Props {
  state: CpuState | null;
  record: StepRecord | null;
  history: StepRecord[];
  memory: number[];
  running: boolean;
  /** ms between instructions during a paced run; the animation is squeezed to fit. */
  runInterval?: number | null;
  animate: boolean;
  onAnimate(on: boolean): void;
  speed: Speed;
  onSpeed(s: Speed): void;
}

const ease = (t: number) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);
const cx = (id: UnitId) => BOX[id].x + BOX[id].w / 2;
const cy = (id: UnitId) => BOX[id].y + BOX[id].h / 2;

export function Datapath({ state, record, history, memory, running, runInterval, animate, onAnimate, speed, onSpeed }: Props) {
  const events = record?.events ?? [];
  const msPerOp = runInterval ? Math.min(SPEED_MS[speed], (runInterval * 0.85) / Math.max(1, events.length)) : SPEED_MS[speed];
  const player = usePlayer(events.length, record, animate && !running, msPerOp);

  // Latch values from before this instruction, so the animation starts from the old state.
  const prevInternal = useRef<Record<string, number>>({});
  const [before, setBefore] = useState<Record<string, number>>({});
  useLayoutEffect(() => {
    setBefore(prevInternal.current);
  }, [record]);
  useEffect(() => {
    if (state) prevInternal.current = state.internal;
  }, [state]);

  const done = Math.floor(player.pos);
  const current = done < events.length ? events[done] : null;
  const t = ease(player.pos - done);
  const snap = useMemo(
    () => (state ? snapshotAt(record, state, before, done) : null),
    [state, record, before, done],
  );

  if (!state || !snap) {
    return <Panel title="Datapath"><p className="muted pad">Connecting…</p></Panel>;
  }

  const active = (id: UnitId) =>
    current ? (current.source === id ? " src" : current.dest === id ? " dst" : "") : "";
  const stage: Stage | null = current?.stage ?? null;
  const curRoute = current ? route(current.source, current.dest, current.bus) : null;
  const tokenAt = curRoute && curRoute.kind === "path" ? pointAt(curRoute.points, t) : null;
  const activeReg = current && (current.source === "REGFILE" || current.dest === "REGFILE") ? registerIn(current.label) : null;

  // Console output that has already "arrived".
  const consoleDone = !record || !record.output.length || done >= events.length ||
    events.slice(0, done).some((e) => e.dest === "CONSOLE");
  const output = consoleDone ? state.output : state.output.slice(0, state.output.length - record!.output.length);

  // Memory window around the last address on the address bus (or PC).
  const size = memory.length;
  const focus = snap.memFocus ?? state.registers.PC;
  const ROWS = 9;
  const start = Math.max(0, Math.min(size - ROWS, focus - 4));
  const memHot = current && (current.source === "MEMORY" || current.dest === "MEMORY");
  const memWriting = memHot && current!.dest === "MEMORY" && current!.bus === "DATA";

  const flags = snap.regs.FLAGS ?? 0;
  const flagText = ["Z", "C", "N", "V"].map((f, i) => ((flags >> i) & 1 ? f : f.toLowerCase())).join(" ");

  const regBox = (id: UnitId, label: string, value: string, sub?: string) => {
    const b = BOX[id];
    return (
      <g className={`dp-unit${active(id)}`} key={id}>
        <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={6} />
        <text x={b.x + 8} y={b.y + 15} className="dp-label">{label}</text>
        {sub && <text x={b.x + b.w - 8} y={b.y + 15} className="dp-sub" textAnchor="end">{sub}</text>}
        <text x={b.x + b.w / 2} y={b.y + 36} className="dp-value" textAnchor="middle">{value}</text>
      </g>
    );
  };

  const caption = !record
    ? "Step an instruction to see its data move through the processor."
    : current
      ? current.label
      : `${record.text || "illegal instruction"}: ${events.length} micro-operations, ${record.cycles} memory cycle${record.cycles === 1 ? "" : "s"}`;

  return (
    <Panel
      title="Datapath"
      className="datapath-panel"
      actions={
        <>
          <label className="check" title="Animate each micro-operation of the last instruction">
            <input type="checkbox" checked={animate} onChange={(e) => onAnimate(e.target.checked)} /> Animate
          </label>
          <Segmented<Speed> label="Animation speed" options={SPEEDS} value={speed} onChange={onSpeed} />
        </>
      }
    >
      <Pipeline record={record} history={history} activeStage={stage} />
      <div className="dp-wrap">
        <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="datapath" role="img"
             aria-label="CPU datapath: registers, ALU, control unit, memory and the buses between them">
          {/* ---------------- static wiring ---------------- */}
          <g className="dp-wires">
            <path d={`M${LEFT_LANE},${INT_Y} H${cx("CONSOLE")}`} className="dp-bus int" />
            <path d={`M${LEFT_LANE},${CTL_Y} H${RIGHT_LANE}`} className="dp-bus ctl" />
            <path d={`M${LEFT_LANE},${CTL_Y} V${INT_Y}`} className="dp-wire" />
            <path d={`M${RIGHT_LANE},${CTL_Y} V${INT_Y}`} className="dp-wire" />
            {(["PC", "IR", "SP", "FLAGS", "MAR", "MDR", "EXT"] as UnitId[]).map((u) => (
              <path key={u} d={toPath(stub(u, 0).slice(0, 2))} className="dp-wire" />
            ))}
            {(["REGFILE", "ALU", "CONSOLE"] as UnitId[]).map((u) => (
              <path key={u} d={toPath(stub(u, INT_Y))} className="dp-wire" />
            ))}
            {(["REGFILE", "ALU", "DECODER", "CONTROL"] as UnitId[]).map((u) => (
              <path key={`c${u}`} d={toPath(stub(u, CTL_Y))} className="dp-wire ctl" />
            ))}
            <path d={`M${BOX.MAR.x + BOX.MAR.w},${cy("MAR")} H${MEM_X}`} className="dp-bus addr" />
            <path d={`M${BOX.MDR.x + BOX.MDR.w},${cy("MDR")} H${MEM_X}`} className="dp-bus data" />
            <text x={LEFT_LANE + 6} y={INT_Y - 6} className="dp-buslabel">INTERNAL BUS</text>
            <text x={LEFT_LANE + 6} y={CTL_Y - 6} className="dp-buslabel">CONTROL</text>
            <text x={BOX.MAR.x + BOX.MAR.w + 6} y={cy("MAR") - 6} className="dp-buslabel">ADDRESS</text>
            <text x={BOX.MDR.x + BOX.MDR.w + 6} y={cy("MDR") - 6} className="dp-buslabel">DATA</text>
          </g>

          {/* transfers already completed in this instruction */}
          <g className="dp-trail">
            {events.slice(0, done).map((e, i) => {
              const r = route(e.source, e.dest, e.bus);
              return r.kind === "path" ? (
                <path key={i} d={toPath(r.points)} className={`stage-${e.stage.toLowerCase()}`} />
              ) : null;
            })}
          </g>

          {/* ---------------- components ---------------- */}
          <g className={`dp-unit control${active("CONTROL")}`}>
            <rect x={BOX.CONTROL.x} y={BOX.CONTROL.y} width={BOX.CONTROL.w} height={BOX.CONTROL.h} rx={8} />
            <text x={BOX.CONTROL.x + 8} y={BOX.CONTROL.y + 16} className="dp-label">CONTROL UNIT</text>
            <text x={CONTROL_TEXT_X} y={BOX.CONTROL.y + 40} className={`dp-stage${stage ? ` stage-${stage.toLowerCase()}` : ""}`} textAnchor="middle">
              {stage ?? (record ? "DONE" : "IDLE")}
            </text>
            <text x={CONTROL_TEXT_X} y={BOX.CONTROL.y + 62} className="dp-sub" textAnchor="middle">{record?.text ?? ""}</text>
          </g>
          <g className={`dp-unit decoder${active("DECODER")}`}>
            <rect x={BOX.DECODER.x} y={BOX.DECODER.y} width={BOX.DECODER.w} height={BOX.DECODER.h} rx={5} />
            <text x={BOX.DECODER.x + 8} y={BOX.DECODER.y + 14} className="dp-label">DECODER</text>
            <text x={BOX.DECODER.x + 8} y={BOX.DECODER.y + 33} className="dp-small">
              {(snap.decoded ?? "").replace(/ rd=.*/, "")}
            </text>
            <text x={BOX.DECODER.x + 8} y={BOX.DECODER.y + 44} className="dp-tiny">
              {(snap.decoded ?? "").replace(/^[A-Z]+: /, "")}
            </text>
          </g>

          {regBox("PC", "PC", hex(snap.regs.PC ?? 0))}
          {regBox("IR", "IR", hex(snap.regs.IR ?? 0))}
          {regBox("SP", "SP", hex(snap.regs.SP ?? 0))}
          {regBox("FLAGS", "FLAGS", flagText)}
          {regBox("MAR", "MAR", hex(snap.internal.MAR ?? 0), "address")}
          {regBox("MDR", "MDR", hex(snap.internal.MDR ?? 0), "data")}
          {regBox("EXT", "EXT", hex(snap.internal.EXT ?? 0), "operand")}

          <g className={`dp-unit${active("REGFILE")}`}>
            <rect x={BOX.REGFILE.x} y={BOX.REGFILE.y} width={BOX.REGFILE.w} height={BOX.REGFILE.h} rx={6} />
            <text x={BOX.REGFILE.x + 8} y={BOX.REGFILE.y + 16} className="dp-label">REGISTER FILE</text>
            {Array.from({ length: 8 }, (_, i) => {
              const name = `R${i}`;
              const y = BOX.REGFILE.y + 28 + i * 27;
              const hot = activeReg === name;
              const changed = !!record?.reg_changes[name] && done >= events.length;
              return (
                <g key={name} className={`dp-regrow${hot ? " hot" : ""}${changed ? " changed" : ""}`}>
                  <rect x={BOX.REGFILE.x + 6} y={y} width={BOX.REGFILE.w - 12} height={23} rx={4} />
                  <text x={BOX.REGFILE.x + 16} y={y + 16} className="dp-regname">{name}</text>
                  <text x={BOX.REGFILE.x + BOX.REGFILE.w - 16} y={y + 16} className="dp-regval" textAnchor="end">
                    {hex(snap.regs[name] ?? 0)}
                  </text>
                </g>
              );
            })}
          </g>

          <g className={`dp-unit alu${active("ALU")}`}>
            <polygon points={aluShape()} />
            <text x={cx("ALU")} y={BOX.ALU.y + 26} className="dp-label" textAnchor="middle">ALU</text>
            <text x={BOX.ALU.x + 34} y={BOX.ALU.y + 56} className="dp-small">A {snap.alu.a !== undefined ? hex(snap.alu.a) : "—"}</text>
            <text x={BOX.ALU.x + 34} y={BOX.ALU.y + 76} className="dp-small">B {snap.alu.b !== undefined ? hex(snap.alu.b) : "—"}</text>
            <text x={cx("ALU")} y={BOX.ALU.y + 104} className="dp-tiny" textAnchor="middle">
              {current?.source === "ALU" && current.dest === "ALU" ? current.label.replace(/^ALU: /, "") : snap.alu.expr ?? ""}
            </text>
          </g>

          <g className={`dp-unit memory${active("MEMORY")}`}>
            <rect x={BOX.MEMORY.x} y={BOX.MEMORY.y} width={BOX.MEMORY.w} height={BOX.MEMORY.h} rx={6} />
            <text x={BOX.MEMORY.x + 8} y={BOX.MEMORY.y + 16} className="dp-label">MEMORY</text>
            <text x={BOX.MEMORY.x + BOX.MEMORY.w - 8} y={BOX.MEMORY.y + 16} className="dp-sub" textAnchor="end">{size} words</text>
            {Array.from({ length: Math.min(ROWS, size) }, (_, i) => {
              const addr = start + i;
              const value = snap.memOld.get(addr) ?? memory[addr] ?? 0;
              const isFocus = addr === focus;
              const cls = isFocus ? (memHot ? (memWriting ? " write" : " read") : " focus") : "";
              const y = BOX.MEMORY.y + 26 + i * 27;
              return (
                <g key={addr} className={`dp-memrow${cls}`}>
                  <rect x={BOX.MEMORY.x + 6} y={y} width={BOX.MEMORY.w - 12} height={23} rx={4} />
                  <text x={BOX.MEMORY.x + 12} y={y + 16} className="dp-memaddr">{hex(addr)}</text>
                  <text x={BOX.MEMORY.x + BOX.MEMORY.w - 12} y={y + 16} className="dp-regval" textAnchor="end">{hex(value)}</text>
                </g>
              );
            })}
          </g>

          <g className={`dp-unit${active("CONSOLE")}`}>
            <rect x={BOX.CONSOLE.x} y={BOX.CONSOLE.y} width={BOX.CONSOLE.w} height={BOX.CONSOLE.h} rx={6} />
            <text x={BOX.CONSOLE.x + 8} y={BOX.CONSOLE.y + 15} className="dp-label">CONSOLE</text>
            <text x={BOX.CONSOLE.x + BOX.CONSOLE.w - 10} y={BOX.CONSOLE.y + 31} className="dp-value small" textAnchor="end">
              {output.length ? output[output.length - 1] : "—"}
            </text>
          </g>

          {/* ---------------- the transfer in flight ---------------- */}
          {current && curRoute?.kind === "path" && (
            <path d={toPath(curRoute.points)} className={`dp-live stage-${current.stage.toLowerCase()}`} />
          )}
          {current && curRoute?.kind === "pulse" && (
            <circle cx={curRoute.points[0][0]} cy={curRoute.points[0][1]} r={18 + 30 * t}
                    className={`dp-pulse stage-${current.stage.toLowerCase()}`} style={{ opacity: 1 - t }} />
          )}
          {current && tokenAt && current.value !== null && (
            <g className={`dp-token stage-${current.stage.toLowerCase()}`} transform={`translate(${tokenAt[0]},${tokenAt[1]})`}>
              <rect x={-30} y={-11} width={60} height={22} rx={11} />
              <text y={4} textAnchor="middle">{hex(current.value)}</text>
            </g>
          )}
          {current && tokenAt && current.value === null && (
            <circle cx={tokenAt[0]} cy={tokenAt[1]} r={7} className={`dp-dot stage-${current.stage.toLowerCase()}`} />
          )}
        </svg>
      </div>
      <div className="dp-caption">
        <div className="dp-controls">
          <button className="btn small" onClick={player.replay} disabled={!events.length} title="Replay this instruction">⟲</button>
          <button className="btn small" onClick={player.back} disabled={!events.length || player.pos <= 0} title="Previous micro-operation">◀</button>
          <button className="btn small" onClick={player.toggle} disabled={!events.length} title={player.playing ? "Pause animation" : "Play animation"}>
            {player.playing ? "❚❚" : "▶"}
          </button>
          <button className="btn small" onClick={player.forward} disabled={!events.length || player.pos >= events.length} title="Next micro-operation">▶|</button>
        </div>
        {record && <span className="dp-progress">{Math.min(done + (current ? 1 : 0), events.length)}/{events.length}</span>}
        {stage && <span className={`dp-stagechip stage-${stage.toLowerCase()}`}>{stage}</span>}
        <code className="dp-caption-text">{running ? "Running: animation resumes when execution stops." : caption}</code>
      </div>
    </Panel>
  );
}

const CONTROL_TEXT_X = 575;

function aluShape(): string {
  const { x, y, w, h } = BOX.ALU;
  const inset = 26;
  return [
    [x, y], [x + w, y], [x + w - inset, y + h], [x + w / 2 + 16, y + h], [x + w / 2, y + h - 16],
    [x + w / 2 - 16, y + h], [x + inset, y + h],
  ].map((p) => p.join(",")).join(" ");
}
