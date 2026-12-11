import { useEffect, useRef, useState } from "react";
import { bin, fmt, hex, signed, type Fmt } from "../format";
import type { CpuState } from "../types";
import type { Access } from "../useEmulator";
import { Panel, Segmented } from "./Panel";

const COLS = 8;
const ROW_H = 22;
const OVERSCAN = 6;

type CellFmt = "hex" | "dec" | "signed";
const CELL_FORMATS: { id: CellFmt; label: string }[] = [
  { id: "hex", label: "Hex" },
  { id: "dec", label: "Dec" },
  { id: "signed", label: "±Dec" },
];

interface Props {
  memory: number[];
  state: CpuState | null;
  access: Access;
  fmt: Fmt;
}

function parseAddress(text: string): number | null {
  const t = text.trim().toLowerCase();
  if (!t) return null;
  const v = t.startsWith("0x") ? parseInt(t.slice(2), 16) : /^[0-9a-f]+h$/.test(t) ? parseInt(t, 16) : parseInt(t, 10);
  return Number.isFinite(v) ? v : null;
}

export function MemoryView({ memory, state, access, fmt: globalFmt }: Props) {
  const scroller = useRef<HTMLDivElement>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [height, setHeight] = useState(300);
  const [selected, setSelected] = useState<number | null>(null);
  const [goto, setGoto] = useState("");
  const [cellFmt, setCellFmt] = useState<CellFmt>("hex");

  // Follow the global format where it makes sense in a narrow cell.
  useEffect(() => {
    if (globalFmt !== "bin") setCellFmt(globalFmt);
  }, [globalFmt]);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setHeight(el.clientHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const rows = Math.ceil(memory.length / COLS);
  const first = Math.max(0, Math.floor(scrollTop / ROW_H) - OVERSCAN);
  const last = Math.min(rows, Math.ceil((scrollTop + height) / ROW_H) + OVERSCAN);

  const pc = state?.registers.PC ?? 0;
  const sp = state?.registers.SP ?? 0;
  const nextLen = state?.next.words?.length ?? 1;
  const [stackLo, stackHi] = state?.memory_map.stack ?? [0, 0];
  const [progLo, progHi] = state?.memory_map.program ?? [0, 0];
  const latest = (state?.steps ?? 0) - 1;

  const scrollTo = (addr: number) => {
    const el = scroller.current;
    if (!el || addr < 0 || addr >= memory.length) return;
    const top = Math.floor(addr / COLS) * ROW_H;
    if (top < el.scrollTop || top > el.scrollTop + el.clientHeight - ROW_H * 2) {
      el.scrollTop = Math.max(0, top - el.clientHeight / 3);
    }
    setSelected(addr);
  };

  const cellClass = (addr: number) => {
    const cls = ["cell"];
    if (addr >= pc && addr < pc + nextLen) cls.push("pc");
    if (addr >= stackLo) cls.push(addr >= sp && sp < stackHi ? "stack-used" : "stack");
    else if (addr >= progLo && addr < progHi) cls.push("prog");
    if (addr === sp) cls.push("sp");
    const w = access.writes.get(addr);
    const r = access.reads.get(addr);
    if (w !== undefined) cls.push(latest - w === 0 ? "w-hot" : "w-warm");
    else if (r !== undefined) cls.push(latest - r === 0 ? "r-hot" : "r-warm");
    if (addr === selected) cls.push("sel");
    return cls.join(" ");
  };

  const sel = selected ?? pc;
  const selVal = memory[sel];
  const addrDigits = memory.length > 0x10000 - 1 ? 4 : 4;

  return (
    <Panel
      title="Memory"
      className="memory-panel"
      actions={
        <>
          <Segmented<CellFmt> label="Cell format" options={CELL_FORMATS} value={cellFmt} onChange={setCellFmt} />
          <form className="goto" onSubmit={(e) => { e.preventDefault(); const a = parseAddress(goto); if (a !== null) scrollTo(a); }}>
            <input value={goto} onChange={(e) => setGoto(e.target.value)} placeholder="go to 0x…" aria-label="Go to address" />
          </form>
          <button className="btn small" onClick={() => scrollTo(pc)} title="Show the program counter">PC</button>
          <button className="btn small" onClick={() => scrollTo(Math.min(sp, memory.length - 1))} title="Show the top of the stack">SP</button>
        </>
      }
    >
      <div className="mem-inspector">
        {selVal === undefined ? <span className="muted">—</span> : (
          <>
            <b>{hex(sel)}</b>
            <span>hex <code>{hex(selVal)}</code></span>
            <span>dec <code>{selVal}</code></span>
            <span>signed <code>{signed(selVal)}</code></span>
            <span>bin <code>{bin(selVal)}</code></span>
          </>
        )}
      </div>
      <div className="mem-legend">
        <span className="lg pc">PC</span><span className="lg sp">SP</span><span className="lg prog">program</span>
        <span className="lg stack">stack</span><span className="lg r-hot">read</span><span className="lg w-hot">written</span>
      </div>
      <div className={`mem-grid fmt-${cellFmt}`} ref={scroller} onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}>
        <div style={{ height: rows * ROW_H, position: "relative" }}>
          {Array.from({ length: last - first }, (_, i) => {
            const row = first + i;
            const base = row * COLS;
            return (
              <div key={row} className="mem-row" style={{ top: row * ROW_H, height: ROW_H }}>
                <span className="mem-addr">{hex(base, addrDigits)}</span>
                {Array.from({ length: COLS }, (_, c) => {
                  const addr = base + c;
                  if (addr >= memory.length) return <span key={c} className="cell empty" />;
                  return (
                    <button key={c} className={cellClass(addr)} onClick={() => setSelected(addr)}
                            title={`${hex(addr)}: ${hex(memory[addr])} = ${memory[addr]}`}>
                      {fmt(memory[addr], cellFmt)}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>
    </Panel>
  );
}
