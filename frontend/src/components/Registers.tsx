import { bin, fmt, hex, signed, type Fmt } from "../format";
import type { CpuState, FlagName, StepRecord } from "../types";
import { Panel } from "./Panel";

const GPRS = ["R0", "R1", "R2", "R3", "R4", "R5", "R6", "R7"];
const SPECIAL: { name: string; title: string }[] = [
  { name: "PC", title: "Program Counter: address of the next instruction" },
  { name: "SP", title: "Stack Pointer: address of the top stack item" },
  { name: "IR", title: "Instruction Register: the last instruction word fetched" },
];
const FLAGS: { name: FlagName; title: string }[] = [
  { name: "Z", title: "Zero: result was 0" },
  { name: "C", title: "Carry: unsigned carry / borrow / bit shifted out" },
  { name: "N", title: "Negative: bit 15 of the result" },
  { name: "V", title: "Overflow: signed result out of range" },
];

function tooltip(v: number) {
  return `hex ${hex(v)}\ndec ${v}\nsigned ${signed(v)}\nbin ${bin(v)}`;
}

interface Props {
  state: CpuState | null;
  last: StepRecord | null;
  fmt: Fmt;
}

export function Registers({ state, last, fmt: f }: Props) {
  if (!state) return <Panel title="Registers"><p className="muted">Connecting…</p></Panel>;
  const changed = last?.reg_changes ?? {};
  const prevFlags = changed.FLAGS?.[0];

  const row = (name: string, title?: string) => {
    const v = state.registers[name];
    const c = changed[name];
    return (
      <div key={name} className={`reg${c ? " changed" : ""}`} title={`${title ? title + "\n\n" : ""}${tooltip(v)}`}>
        <span className="reg-name">{name}</span>
        <span className="reg-val">{fmt(v, f)}</span>
        <span className="reg-alt">{f === "hex" ? v : hex(v)}</span>
        {c && <span className="reg-prev" title="value before the last instruction">was {fmt(c[0], f === "bin" ? "hex" : f)}</span>}
      </div>
    );
  };

  return (
    <Panel title="Registers">
      <div className={`regs fmt-${f}`}>
        <div className="reg-group">{GPRS.map((n) => row(n))}</div>
        <div className="reg-group">{SPECIAL.map((s) => row(s.name, s.title))}</div>
      </div>
      <div className="flags" aria-label="Status flags">
        <span className="flags-label">FLAGS</span>
        {FLAGS.map(({ name, title }) => {
          const on = state.flags[name];
          const bit = { Z: 1, C: 2, N: 4, V: 8 }[name];
          const flipped = prevFlags !== undefined && !!(prevFlags & bit) !== on;
          return (
            <span key={name} className={`flag${on ? " on" : ""}${flipped ? " flipped" : ""}`} title={title}>
              {name}<small>{on ? "1" : "0"}</small>
            </span>
          );
        })}
      </div>
      <div className="latches" title="Internal latches used by the datapath (not programmer-visible)">
        {["MAR", "MDR", "EXT"].map((n) => (
          <span key={n}><b>{n}</b> {hex(state.internal[n] ?? 0)}</span>
        ))}
      </div>
    </Panel>
  );
}
