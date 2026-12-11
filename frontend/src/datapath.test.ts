import { describe, expect, it } from "vitest";
import pairs from "./__fixtures__/event-pairs.json";
import { BOX, pointAt, route, snapshotAt, type Box, type UnitId } from "./datapath";
import { tokenize } from "./highlight";
import type { BusEvent, CpuState, StepRecord } from "./types";

const inside = (b: Box, [x, y]: [number, number]) => x >= b.x - 1 && x <= b.x + b.w + 1 && y >= b.y - 1 && y <= b.y + b.h + 1;

describe("datapath routing", () => {
  it("has a fixture generated from the emulator", () => {
    expect(pairs.length).toBeGreaterThan(20);
  });

  it.each(pairs as [string, string, BusEvent["bus"]][])("routes %s -> %s over %s", (src, dst, bus) => {
    const r = route(src, dst, bus);
    expect(r.kind).not.toBe("fallback");
    if (src === dst) {
      expect(r.kind).toBe("pulse");
      return;
    }
    expect(r.kind).toBe("path");
    // starts at the source and ends at the destination
    expect(inside(BOX[src as UnitId], r.points[0])).toBe(true);
    expect(inside(BOX[dst as UnitId], r.points[r.points.length - 1])).toBe(true);
    // wires are drawn orthogonally: every segment is horizontal or vertical
    for (let i = 1; i < r.points.length; i++) {
      const [x0, y0] = r.points[i - 1];
      const [x1, y1] = r.points[i];
      expect(x0 === x1 || y0 === y1).toBe(true);
    }
  });

  it("returns a fallback for unknown units", () => {
    expect(route("PC", "NOWHERE", "INTERNAL").kind).toBe("fallback");
  });

  it("interpolates along a polyline", () => {
    const pts: [number, number][] = [[0, 0], [10, 0], [10, 10]];
    expect(pointAt(pts, 0)).toEqual([0, 0]);
    expect(pointAt(pts, 0.5)).toEqual([10, 0]);
    expect(pointAt(pts, 0.75)).toEqual([10, 5]);
    expect(pointAt(pts, 1)).toEqual([10, 10]);
  });
});

describe("snapshotAt (progressive component values)", () => {
  const ev = (stage: BusEvent["stage"], source: string, dest: string, bus: BusEvent["bus"], value: number | null, label: string): BusEvent =>
    ({ stage, source, dest, bus, value, label });
  // ADD R1, R2 with R1=2, R2=3 at address 4
  const record: StepRecord = {
    index: 0, pc: 4, words: [0x20a0], text: "ADD R1, R2", mnemonic: "ADD",
    events: [
      ev("FETCH", "PC", "MAR", "INTERNAL", 4, "MAR <- PC"),
      ev("FETCH", "MEMORY", "MDR", "DATA", 0x20a0, "MDR <- MEM[0x0004]"),
      ev("FETCH", "MDR", "IR", "INTERNAL", 0x20a0, "IR <- MDR"),
      ev("FETCH", "CONTROL", "PC", "CONTROL", 5, "PC <- PC + 1"),
      ev("EXECUTE", "REGFILE", "ALU", "INTERNAL", 2, "ALU.A <- R1 (0x0002)"),
      ev("EXECUTE", "REGFILE", "ALU", "INTERNAL", 3, "ALU.B <- R2 (0x0003)"),
      ev("EXECUTE", "ALU", "ALU", "INTERNAL", 5, "ALU: 0x0002 + 0x0003 = 0x0005"),
      ev("WRITEBACK", "ALU", "REGFILE", "INTERNAL", 5, "R1 <- 0x0005"),
    ],
    reg_changes: { PC: [4, 5], IR: [0, 0x20a0], R1: [2, 5] },
    mem_reads: [], mem_writes: [], output: [], cycles: 1, fault: null, halted: false,
  };
  const state = {
    registers: { R0: 0, R1: 5, R2: 3, R3: 0, R4: 0, R5: 0, R6: 0, R7: 0, PC: 5, SP: 4096, IR: 0x20a0, FLAGS: 0 },
    internal: { MAR: 4, MDR: 0x20a0, EXT: 0 },
  } as unknown as CpuState;
  const before = { MAR: 9, MDR: 9, EXT: 9 };

  it("starts from the values before the instruction", () => {
    const s = snapshotAt(record, state, before, 0);
    expect(s.regs.PC).toBe(4);
    expect(s.regs.R1).toBe(2);
    expect(s.internal.MAR).toBe(9);
  });

  it("applies each transfer as it arrives", () => {
    const s = snapshotAt(record, state, before, 4);
    expect(s.regs.PC).toBe(5);
    expect(s.regs.IR).toBe(0x20a0);
    expect(s.internal.MAR).toBe(4);
    expect(s.regs.R1).toBe(2); // not written back yet
    const s2 = snapshotAt(record, state, before, 7);
    expect(s2.alu).toEqual({ a: 2, b: 3, expr: "0x0002 + 0x0003 = 0x0005" });
  });

  it("ends exactly at the emulator's final state", () => {
    const s = snapshotAt(record, state, before, record.events.length);
    expect(s.regs).toEqual(state.registers);
    expect(s.internal).toEqual(state.internal);
  });
});

describe("syntax highlighting", () => {
  it("classifies tokens", () => {
    const kinds = tokenize("loop: ADD R1, #0x10 ; c").filter((t) => t.text.trim()).map((t) => t.kind);
    expect(kinds).toEqual(["label", "mnemonic", "register", "punct", "number", "comment"]);
  });

  it("does not treat ';' in a character literal as a comment", () => {
    expect(tokenize("MOV R1, #';'").some((t) => t.kind === "comment")).toBe(false);
  });
});
