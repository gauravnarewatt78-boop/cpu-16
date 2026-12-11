export type Fmt = "hex" | "dec" | "signed" | "bin";

export const FORMATS: { id: Fmt; label: string }[] = [
  { id: "hex", label: "Hex" },
  { id: "dec", label: "Dec" },
  { id: "signed", label: "±Dec" },
  { id: "bin", label: "Bin" },
];

export function hex(v: number, digits = 4): string {
  return "0x" + (v >>> 0).toString(16).toUpperCase().padStart(digits, "0");
}

export function signed(v: number): number {
  return v & 0x8000 ? v - 0x10000 : v;
}

export function bin(v: number, grouped = true): string {
  const s = (v & 0xffff).toString(2).padStart(16, "0");
  return grouped ? s.replace(/(.{4})(?=.)/g, "$1 ") : s;
}

export function fmt(v: number, f: Fmt): string {
  switch (f) {
    case "hex":
      return hex(v);
    case "dec":
      return String(v);
    case "signed":
      return String(signed(v));
    case "bin":
      return bin(v);
  }
}
