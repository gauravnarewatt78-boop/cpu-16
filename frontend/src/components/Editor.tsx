import { useEffect, useImperativeHandle, useMemo, useRef, useState, type Ref } from "react";
import { tokenize } from "../highlight";
import type { AsmError } from "../types";

export const LINE_HEIGHT = 20;

export interface EditorHandle {
  goToLine(line: number): void;
}

interface Props {
  value: string;
  onChange(v: string): void;
  onSubmit(): void;
  errors: AsmError[];
  currentLine: number | null;
  readOnly?: boolean;
  /** Source lines with a breakpoint set. */
  breakpoints?: Set<number>;
  /** Lines that hold an instruction (only these can take a breakpoint). */
  breakable?: Set<number>;
  onToggleBreakpoint?(line: number): void;
  ref?: Ref<EditorHandle>;
}

/** A lightweight code editor: a transparent <textarea> over a syntax-highlighted <pre>. */
export function Editor({ value, onChange, onSubmit, errors, currentLine, readOnly, breakpoints, breakable, onToggleBreakpoint, ref }: Props) {
  const ta = useRef<HTMLTextAreaElement>(null);
  const [scroll, setScroll] = useState({ top: 0, left: 0 });
  const lines = useMemo(() => value.split("\n"), [value]);

  const errByLine = useMemo(() => {
    const m = new Map<number, string>();
    for (const e of errors) m.set(e.line, (m.has(e.line) ? m.get(e.line) + "\n" : "") + e.message);
    return m;
  }, [errors]);

  useImperativeHandle(ref, () => ({
    goToLine(line: number) {
      const el = ta.current;
      if (!el) return;
      const start = lines.slice(0, line - 1).reduce((n, l) => n + l.length + 1, 0);
      el.focus();
      el.setSelectionRange(start, start + (lines[line - 1]?.length ?? 0));
      el.scrollTop = Math.max(0, (line - 4) * LINE_HEIGHT);
    },
  }), [lines]);

  // Keep the executing line visible.
  useEffect(() => {
    const el = ta.current;
    if (!el || !currentLine) return;
    const top = (currentLine - 1) * LINE_HEIGHT;
    if (top < el.scrollTop || top > el.scrollTop + el.clientHeight - 2 * LINE_HEIGHT) {
      el.scrollTop = Math.max(0, top - el.clientHeight / 3);
    }
  }, [currentLine]);

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      onSubmit();
    } else if (e.key === "Tab" && !e.shiftKey) {
      e.preventDefault();
      e.currentTarget.setRangeText("    ", e.currentTarget.selectionStart, e.currentTarget.selectionEnd, "end");
      onChange(e.currentTarget.value);
    }
  };

  return (
    <div className="editor">
      <div className="editor-gutter">
        <div style={{ transform: `translateY(${-scroll.top}px)` }}>
          {lines.map((_, i) => {
            const n = i + 1;
            const err = errByLine.get(n);
            const bp = breakpoints?.has(n);
            const canBreak = breakable?.has(n);
            return (
              <div
                key={i}
                className={`gutter-line${n === currentLine ? " cur" : ""}${err ? " err" : ""}${bp ? " bp" : ""}${canBreak ? " can-break" : ""}`}
                title={err ?? (canBreak ? (bp ? "Remove breakpoint" : "Set breakpoint (stop before this instruction)") : undefined)}
                onClick={canBreak || bp ? () => onToggleBreakpoint?.(n) : undefined}
                role={canBreak ? "button" : undefined}
                aria-label={canBreak ? `${bp ? "Remove" : "Set"} breakpoint on line ${n}` : undefined}
                aria-pressed={canBreak ? !!bp : undefined}
              >
                <span className="bp-dot" aria-hidden />
                {n === currentLine ? "▶" : n}
              </div>
            );
          })}
        </div>
      </div>
      <div className="editor-body">
        <pre className="editor-highlight" aria-hidden style={{ transform: `translate(${-scroll.left}px, ${-scroll.top}px)` }}>
          {lines.map((ln, i) => (
            <div key={i} className={`ln${i + 1 === currentLine ? " cur" : ""}${breakpoints?.has(i + 1) ? " bp" : ""}${errByLine.has(i + 1) ? " err" : ""}`}>
              {tokenize(ln).map((t, j) => (
                <span key={j} className={`tk-${t.kind}`}>{t.text}</span>
              ))}
            </div>
          ))}
        </pre>
        <textarea
          ref={ta}
          className="editor-input"
          value={value}
          readOnly={readOnly}
          spellCheck={false}
          autoCapitalize="off"
          autoComplete="off"
          wrap="off"
          aria-label="Assembly source"
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          onScroll={(e) => setScroll({ top: e.currentTarget.scrollTop, left: e.currentTarget.scrollLeft })}
        />
      </div>
    </div>
  );
}
