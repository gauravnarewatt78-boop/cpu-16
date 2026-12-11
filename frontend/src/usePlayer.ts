import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Plays the micro-operations of one instruction. `pos` runs continuously
 * from 0 to `count`: event floor(pos) is in flight, with progress pos % 1.
 * Events before floor(pos) have arrived.
 */
export function usePlayer(count: number, key: unknown, enabled: boolean, msPerOp: number) {
  const [pos, setPos] = useState(count);
  const [playing, setPlaying] = useState(false);
  const posRef = useRef(pos);
  posRef.current = pos;

  // A new instruction arrived: play it from the start (or jump to the end).
  useEffect(() => {
    if (enabled && count > 0) {
      setPos(0);
      setPlaying(true);
    } else {
      setPos(count);
      setPlaying(false);
    }
  }, [key, enabled, count]);

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const next = Math.min(count, posRef.current + (now - last) / msPerOp);
      last = now;
      setPos(next);
      if (next >= count) setPlaying(false);
      else raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, msPerOp, count]);

  const replay = useCallback(() => {
    setPos(0);
    setPlaying(count > 0);
  }, [count]);
  const toggle = useCallback(() => {
    if (posRef.current >= count) {
      setPos(0);
      setPlaying(count > 0);
    } else setPlaying((p) => !p);
  }, [count]);
  const forward = useCallback(() => {
    setPlaying(false);
    setPos((p) => Math.min(count, Math.floor(p) + 1));
  }, [count]);
  const back = useCallback(() => {
    setPlaying(false);
    setPos((p) => Math.max(0, Math.ceil(p) - 1));
  }, []);
  const finish = useCallback(() => {
    setPlaying(false);
    setPos(count);
  }, [count]);

  return { pos, playing, replay, toggle, forward, back, finish };
}
