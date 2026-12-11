// Syntax highlighting for CPU-16 assembly (display only; the backend assembler is authoritative).

export const MNEMONICS = new Set([
  "HALT", "NOP", "MOV", "LOAD", "STORE", "PUSH", "POP", "ADD", "SUB", "MUL", "DIV", "INC", "DEC", "CMP",
  "AND", "OR", "XOR", "NOT", "SHL", "SHR", "JMP", "JZ", "JNZ", "JC", "JNC", "JN", "CALL", "RET", "OUT",
]);

export type TokenKind =
  | "comment" | "label" | "directive" | "mnemonic" | "register" | "number" | "char" | "symbol" | "punct" | "text";

export interface Token {
  text: string;
  kind: TokenKind;
}

const TOKEN = new RegExp(
  [
    "(?<ws>\\s+)",
    "(?<label>[A-Za-z_]\\w*:)",
    "(?<directive>\\.[A-Za-z]+)",
    "(?<char>'(?:\\\\.|[^'\\\\])')",
    "(?<number>#?-?(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|\\d[\\d_]*))",
    "(?<word>#?[A-Za-z_]\\w*)",
    "(?<punct>[\\[\\],+\\-#])",
    "(?<other>.)",
  ].join("|"),
  "y",
);

function commentStart(line: string): number {
  let inQuote = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (inQuote) {
      if (ch === "\\") i++;
      else if (ch === "'") inQuote = false;
    } else if (ch === "'") inQuote = true;
    else if (ch === ";") return i;
  }
  return -1;
}

export function tokenize(line: string): Token[] {
  const out: Token[] = [];
  const c = commentStart(line);
  const code = c >= 0 ? line.slice(0, c) : line;
  TOKEN.lastIndex = 0;
  let seenOp = false;
  let m: RegExpExecArray | null;
  while (TOKEN.lastIndex < code.length && (m = TOKEN.exec(code))) {
    const g = m.groups!;
    const text = m[0];
    let kind: TokenKind = "text";
    if (g.ws) kind = "text";
    else if (g.label && !seenOp) kind = "label";
    else if (g.directive) {
      kind = "directive";
      seenOp = true;
    } else if (g.char) kind = "char";
    else if (g.number) kind = "number";
    else if (g.word) {
      const w = text.replace("#", "");
      if (/^[Rr][0-7]$/.test(w)) kind = "register";
      else if (!seenOp && MNEMONICS.has(w.toUpperCase())) {
        kind = "mnemonic";
        seenOp = true;
      } else kind = "symbol";
    } else if (g.punct) kind = "punct";
    out.push({ text, kind });
  }
  if (c >= 0) out.push({ text: line.slice(c), kind: "comment" });
  return out;
}
