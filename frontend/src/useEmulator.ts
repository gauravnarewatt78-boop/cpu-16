import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "./api";
import type { AsmError, AssembleResponse, CpuState, StepRecord, StopReason } from "./types";

const HISTORY_CAP = 2000;
const RUN_BATCH = 20_000;

/** Run speeds: instructions per second, or "max" (as fast as the server can go, in batches). */
export type RunSpeed = "max" | 20 | 4 | 1;
const ACCESS_WINDOW = 8; // how many steps a memory access stays highlighted

/** Last step index at which each address was read / written. */
export interface Access {
  reads: Map<number, number>;
  writes: Map<number, number>;
}

const emptyAccess = (): Access => ({ reads: new Map(), writes: new Map() });

export function useEmulator(initialSource: string) {
  const [state, setState] = useState<CpuState | null>(null);
  const [memory, setMemory] = useState<number[]>([]);
  const [history, setHistory] = useState<StepRecord[]>([]);
  const [program, setProgram] = useState<AssembleResponse | null>(null); // last successful assembly
  const [errors, setErrors] = useState<AsmError[]>([]);
  const [running, setRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastStop, setLastStop] = useState<StopReason | null>(null);
  const [access, setAccess] = useState<Access>(emptyAccess);

  const sid = useRef<string | null>(null);
  const runningRef = useRef(false);
  const lastSource = useRef(initialSource);
  const config = useRef({ memory_size: 4096, stack_size: 256 });

  // -- helpers -------------------------------------------------------------- //
  const clearTrace = () => {
    setHistory([]);
    setAccess(emptyAccess());
    setLastStop(null);
  };

  const noteRecords = useCallback((records: StepRecord[], patchMemory: boolean) => {
    if (!records.length) return;
    if (patchMemory && records.some((r) => r.mem_writes.length)) {
      setMemory((prev) => {
        const next = prev.slice();
        for (const r of records) for (const [a, , v] of r.mem_writes) next[a] = v;
        return next;
      });
    }
    setHistory((prev) => prev.concat(records).slice(-HISTORY_CAP));
    setAccess((prev) => {
      const latest = records[records.length - 1].index;
      const keep = (m: Map<number, number>) =>
        new Map([...m].filter(([, idx]) => latest - idx < ACCESS_WINDOW));
      const reads = keep(prev.reads);
      const writes = keep(prev.writes);
      for (const r of records) {
        if (latest - r.index >= ACCESS_WINDOW) continue;
        r.mem_reads.forEach((a) => reads.set(a, r.index));
        r.mem_writes.forEach(([a]) => writes.set(a, r.index));
      }
      return { reads, writes };
    });
  }, []);

  /** Run an API call; if the server lost our session (restart), make a new one and retry once. */
  const withSession = useCallback(async <T,>(fn: (id: string) => Promise<T>): Promise<T> => {
    const ensure = async () => {
      const s = await api.createSession(config.current.memory_size, config.current.stack_size);
      sid.current = s.id;
      setState(s.state);
      setMemory(s.memory);
      const a = await api.assemble(s.id, lastSource.current);
      if (a.ok) {
        setProgram(a);
        setMemory(a.memory!);
        setState(a.state);
      }
      return s.id;
    };
    const id = sid.current ?? (await ensure());
    try {
      return await fn(id);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return fn(await ensure());
      throw e;
    }
  }, []);

  const guard = useCallback(async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, []);

  // -- actions -------------------------------------------------------------- //
  const assemble = useCallback(
    (source: string) =>
      guard(async () => {
        lastSource.current = source;
        const res = await withSession((id) => api.assemble(id, source));
        setErrors(res.errors);
        setState(res.state);
        if (res.ok) {
          setProgram(res);
          setMemory(res.memory!);
          clearTrace();
        }
      }),
    [guard, withSession],
  );

  const step = useCallback(
    () =>
      guard(async () => {
        const res = await withSession((id) => api.step(id, 1));
        noteRecords(res.records, true);
        setState(res.state);
        setLastStop(null);
      }),
    [guard, withSession, noteRecords],
  );

  /** Run one instruction at a time with a delay, checking breakpoints here. */
  const runPaced = useCallback(async (breakpoints: number[], ips: number) => {
    const bps = new Set(breakpoints);
    const interval = 1000 / ips;
    while (runningRef.current) {
      const started = performance.now();
      const res = await withSession((id) => api.step(id, 1));
      noteRecords(res.records, true);
      setState(res.state);
      const s = res.state;
      if (s.status === "HALTED") return setLastStop("HALTED");
      if (s.status === "FAULTED") return setLastStop("FAULTED");
      if (!res.records.length) return;
      // the instruction we started on has executed, so any breakpoint now stops us
      if (bps.has(s.registers.PC)) return setLastStop("BREAKPOINT");
      const wait = interval - (performance.now() - started);
      await new Promise((r) => setTimeout(r, Math.max(0, wait)));
    }
  }, [withSession, noteRecords]);

  const run = useCallback(
    (breakpoints: number[], speed: RunSpeed = "max") =>
      guard(async () => {
        runningRef.current = true;
        setRunning(true);
        setLastStop(null);
        try {
          if (speed !== "max") {
            await runPaced(breakpoints, speed);
            return;
          }
          let resume = true;
          while (runningRef.current) {
            const res = await withSession((id) => api.run(id, RUN_BATCH, breakpoints, resume));
            if (res.memory) setMemory(res.memory);
            else if (res.memory_patch?.length) {
              setMemory((prev) => {
                const next = prev.slice();
                for (const [a, v] of res.memory_patch!) next[a] = v;
                return next;
              });
            }
            noteRecords(res.records, false);
            setState(res.state);
            if (res.reason !== "STEP_LIMIT") {
              setLastStop(res.reason);
              break;
            }
            resume = false;
            await new Promise((r) => setTimeout(r, 0)); // let the UI paint and Pause register
          }
        } finally {
          runningRef.current = false;
          setRunning(false);
        }
      }),
    [guard, withSession, noteRecords, runPaced],
  );

  /** Undo the last `count` instructions on the server and roll the view back to match. */
  const stepBack = useCallback(
    (count = 1) =>
      guard(async () => {
        if (count < 1) return;
        const res = await withSession((id) => api.stepBack(id, count));
        if (res.memory_patch.length) {
          setMemory((prev) => {
            const next = prev.slice();
            for (const [a, v] of res.memory_patch) next[a] = v;
            return next;
          });
        }
        setHistory((prev) => prev.filter((r) => r.index < res.state.steps));
        setAccess(emptyAccess());
        setLastStop(null);
        setState(res.state);
      }),
    [guard, withSession],
  );

  const pause = useCallback(() => {
    runningRef.current = false;
  }, []);

  const reset = useCallback(
    () =>
      guard(async () => {
        runningRef.current = false;
        const res = await withSession((id) => api.reset(id));
        setState(res.state);
        setMemory(res.memory);
        clearTrace();
      }),
    [guard, withSession],
  );

  const configure = useCallback(
    (memory_size: number, stack_size: number) =>
      guard(async () => {
        config.current = { memory_size, stack_size };
        const res = await withSession((id) => api.configure(id, memory_size, stack_size));
        setState(res.state);
        setMemory(res.memory);
        clearTrace();
        if (!res.state.program_loaded) setProgram(null);
      }),
    [guard, withSession],
  );

  // Create a session and assemble the starting program once.
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void assemble(initialSource);
  }, [assemble, initialSource]);

  return {
    state, memory, history, program, errors, running, busy, error, lastStop, access,
    assemble, step, stepBack, run, pause, reset, configure,
    lastRecord: history.length ? history[history.length - 1] : null,
  };
}

export type Emulator = ReturnType<typeof useEmulator>;
