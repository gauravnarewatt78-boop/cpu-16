// Geometry of the datapath diagram and the routing of every bus transfer.
//
// Components hang off two shared lanes: the INTERNAL bus (bottom) and the
// CONTROL lane (top). The two stacked register columns reach those lanes
// through vertical drop-lanes. MAR and MDR talk to memory over dedicated
// ADDRESS and DATA buses. Every transfer the emulator reports (source, dest,
// bus) maps to a polyline here; a value token is animated along it.

import type { BusEvent, CpuState, StepRecord } from "./types";

export type UnitId =
  | "PC" | "IR" | "SP" | "FLAGS" | "MAR" | "MDR" | "EXT"
  | "REGFILE" | "ALU" | "MEMORY" | "DECODER" | "CONTROL" | "CONSOLE";

export interface Box { x: number; y: number; w: number; h: number }
export type Pt = [number, number];

export const VIEW = { w: 960, h: 480 };
export const INT_Y = 418;   // internal bus
export const CTL_Y = 116;   // control lane
export const LEFT_LANE = 166;
export const RIGHT_LANE = 588;
export const MEM_X = 800;

export const BOX: Record<UnitId, Box> = {
  CONTROL: { x: 330, y: 12, w: 330, h: 80 },
  DECODER: { x: 340, y: 36, w: 166, h: 48 },
  PC: { x: 24, y: 146, w: 120, h: 46 },
  IR: { x: 24, y: 210, w: 120, h: 46 },
  SP: { x: 24, y: 274, w: 120, h: 46 },
  FLAGS: { x: 24, y: 338, w: 120, h: 46 },
  REGFILE: { x: 190, y: 140, w: 176, h: 250 },
  ALU: { x: 404, y: 160, w: 160, h: 150 },
  MAR: { x: 610, y: 146, w: 120, h: 46 },
  MDR: { x: 610, y: 226, w: 120, h: 46 },
  EXT: { x: 610, y: 306, w: 120, h: 46 },
  MEMORY: { x: MEM_X, y: 112, w: 140, h: 280 },
  CONSOLE: { x: MEM_X, y: 428, w: 140, h: 40 },
};

/** Where the control unit's own wire leaves (the sequencer, right of the decoder). */
const CONTROL_PORT_X = 575;

const LEFT = new Set<UnitId>(["PC", "IR", "SP", "FLAGS"]);
const RIGHT = new Set<UnitId>(["MAR", "MDR", "EXT"]);
const CONTROL_SIDE = new Set<UnitId>(["CONTROL", "DECODER"]);

const cx = (b: Box) => b.x + b.w / 2;
const cy = (b: Box) => b.y + b.h / 2;

/** Path from a unit's port to a lane (y coordinate). */
export function stub(u: UnitId, laneY: number): Pt[] {
  const b = BOX[u];
  if (LEFT.has(u)) return [[b.x + b.w, cy(b)], [LEFT_LANE, cy(b)], [LEFT_LANE, laneY]];
  if (RIGHT.has(u)) return [[b.x, cy(b)], [RIGHT_LANE, cy(b)], [RIGHT_LANE, laneY]];
  switch (u) {
    case "REGFILE":
    case "ALU":
      return laneY === INT_Y ? [[cx(b), b.y + b.h], [cx(b), INT_Y]] : [[cx(b), b.y], [cx(b), CTL_Y]];
    case "CONTROL":
      return [[CONTROL_PORT_X, b.y + b.h], [CONTROL_PORT_X, CTL_Y]];
    case "DECODER":
      return [[cx(b), b.y + b.h], [cx(b), CTL_Y]];
    case "CONSOLE":
      return [[cx(b), b.y], [cx(b), INT_Y]];
    case "MEMORY":
      return [[cx(b), b.y + b.h], [cx(b), INT_Y]];
  }
  return [];
}

export interface Route {
  kind: "path" | "pulse" | "fallback";
  points: Pt[];
}

export function route(src: string, dst: string, bus: BusEvent["bus"]): Route {
  const s = src as UnitId;
  const d = dst as UnitId;
  if (!(s in BOX) || !(d in BOX)) return { kind: "fallback", points: [] };
  if (s === d) return { kind: "pulse", points: [[cx(BOX[s]), cy(BOX[s])]] };

  // Decoder -> sequencer, inside the control unit.
  if (CONTROL_SIDE.has(s) && CONTROL_SIDE.has(d)) {
    const y = cy(BOX.DECODER);
    const a: Pt = [BOX.DECODER.x + BOX.DECODER.w, y];
    const b: Pt = [CONTROL_PORT_X - 28, y];
    return { kind: "path", points: s === "DECODER" ? [a, b] : [b, a] };
  }

  // Dedicated memory buses.
  const memPeer = s === "MEMORY" ? d : d === "MEMORY" ? s : null;
  if (memPeer === "MAR" || memPeer === "MDR") {
    const y = cy(BOX[memPeer]);
    const a: Pt = [BOX[memPeer].x + BOX[memPeer].w, y];
    const b: Pt = [MEM_X, y];
    return { kind: "path", points: s === "MEMORY" ? [b, a] : [a, b] };
  }

  // Same register column: travel along the shared drop-lane.
  for (const [col, lane] of [[LEFT, LEFT_LANE], [RIGHT, RIGHT_LANE]] as const) {
    if (col.has(s) && col.has(d)) {
      const sp = stub(s, 0)[0];
      const dp = stub(d, 0)[0];
      return { kind: "path", points: [sp, [lane, sp[1]], [lane, dp[1]], dp] };
    }
  }

  const useControl = bus === "CONTROL" || CONTROL_SIDE.has(s) || CONTROL_SIDE.has(d);
  const laneY = useControl && s !== "CONSOLE" && d !== "CONSOLE" ? CTL_Y : INT_Y;
  return { kind: "path", points: [...stub(s, laneY), ...stub(d, laneY).reverse()] };
}

/** Point at fraction t (0..1) along a polyline. */
export function pointAt(points: Pt[], t: number): Pt {
  if (points.length === 1) return points[0];
  const seg: number[] = [];
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const l = Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
    seg.push(l);
    total += l;
  }
  let dist = Math.max(0, Math.min(1, t)) * total;
  for (let i = 0; i < seg.length; i++) {
    if (dist <= seg[i] || i === seg.length - 1) {
      const f = seg[i] === 0 ? 0 : dist / seg[i];
      const [x0, y0] = points[i];
      const [x1, y1] = points[i + 1];
      return [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f];
    }
    dist -= seg[i];
  }
  return points[points.length - 1];
}

export const toPath = (pts: Pt[]) => pts.map((p, i) => `${i ? "L" : "M"}${p[0]},${p[1]}`).join(" ");

// --------------------------------------------------------------------------- //
// What every component shows after the first `done` events of a step.
// --------------------------------------------------------------------------- //
export interface Snapshot {
  regs: Record<string, number>;
  internal: Record<string, number>;
  alu: { a?: number; b?: number; expr?: string };
  decoded?: string;
  memFocus: number | null;
  memOld: Map<number, number>; // writes not yet performed: address -> old value
}

const VISIBLE_REGS = new Set(["PC", "IR", "SP", "FLAGS"]);
const LATCHES = new Set(["MAR", "MDR", "EXT"]);

export function snapshotAt(record: StepRecord | null, state: CpuState, before: Record<string, number>, done: number): Snapshot {
  const snap: Snapshot = { regs: { ...state.registers }, internal: { ...state.internal }, alu: {}, memFocus: null, memOld: new Map() };
  if (!record) return snap;
  const events = record.events;
  const finished = done >= events.length;
  if (!finished) {
    for (const [k, [old]] of Object.entries(record.reg_changes)) snap.regs[k] = old;
    snap.internal = { ...before };
    for (const [addr, old] of record.mem_writes) snap.memOld.set(addr, old);
  }
  for (let i = 0; i < Math.min(done, events.length); i++) {
    const e = events[i];
    if (e.dest === "MEMORY" && e.bus === "ADDRESS" && e.value !== null) snap.memFocus = e.value;
    if (e.dest === "MEMORY" && e.bus === "DATA" && snap.memFocus !== null) snap.memOld.delete(snap.memFocus);
    if (e.dest === "DECODER") snap.decoded = undefined;
    if (e.source === "DECODER" && e.dest === "CONTROL") snap.decoded = e.label;
    if (e.dest === "ALU" && e.label.startsWith("ALU.A")) snap.alu.a = e.value ?? undefined;
    if (e.dest === "ALU" && e.label.startsWith("ALU.B")) snap.alu.b = e.value ?? undefined;
    if (e.source === "ALU" && (e.dest === "ALU" || e.dest === "MAR")) snap.alu.expr = e.label.replace(/^ALU: /, "");
    if (finished || e.value === null) continue;
    if (VISIBLE_REGS.has(e.dest)) snap.regs[e.dest] = e.value;
    else if (LATCHES.has(e.dest)) snap.internal[e.dest] = e.value;
    else if (e.dest === "REGFILE") {
      const m = /^(R[0-7]) <-/.exec(e.label);
      if (m) snap.regs[m[1]] = e.value;
    }
  }
  return snap;
}

/** Register named in a micro-op label, e.g. "ALU.A <- R1 (0x0002)" -> "R1". */
export function registerIn(label: string): string | null {
  const m = /\bR([0-7])\b/.exec(label);
  return m ? `R${m[1]}` : null;
}
