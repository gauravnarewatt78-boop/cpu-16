// Shapes of the JSON returned by the FastAPI backend (backend/api/session.py).

export type Status = "READY" | "HALTED" | "FAULTED";
export type Stage = "FETCH" | "DECODE" | "EXECUTE" | "MEMORY" | "WRITEBACK";
export type FlagName = "Z" | "C" | "N" | "V";
export type StopReason = "HALTED" | "FAULTED" | "BREAKPOINT" | "STEP_LIMIT";

export interface Fault {
  code: string;
  message: string;
  address: number | null;
}

export interface BusEvent {
  stage: Stage;
  source: string;
  dest: string;
  bus: "ADDRESS" | "DATA" | "INTERNAL" | "CONTROL";
  value: number | null;
  label: string;
}

export interface StepRecord {
  index: number;
  pc: number;
  words: number[];
  text: string;
  mnemonic: string;
  events: BusEvent[];
  reg_changes: Record<string, [number, number]>;
  mem_reads: number[];
  mem_writes: [number, number, number][];
  output: number[];
  cycles: number;
  fault: Fault | null;
  halted: boolean;
}

export interface NextInstruction {
  address: number;
  line: number | null;
  valid: boolean;
  error?: string;
  word?: number;
  binary?: string;
  fields?: { opcode: number; rd: number; rs: number; mode: number };
  mnemonic?: string;
  text?: string;
  ext?: number | null;
  words?: number[];
  summary?: string;
  operation?: string;
  category?: string;
  flags_affected?: string;
  mode_name?: string;
  detail?: string;
}

export interface CpuState {
  status: Status;
  fault: Fault | null;
  registers: Record<string, number>;
  internal: Record<string, number>;
  flags: Record<FlagName, boolean>;
  steps: number;
  cycles: number;
  output: number[];
  memory_map: { size: number; program: [number, number]; stack: [number, number] };
  config: { memory_size: number; stack_size: number };
  line: number | null;
  next: NextInstruction;
  program_loaded: boolean;
}

export interface AsmError {
  line: number;
  column: number;
  message: string;
}

export interface ListingEntry {
  line: number;
  address: number | null;
  words: number[];
  source: string;
}

export interface AssembleResponse {
  ok: boolean;
  errors: AsmError[];
  listing: ListingEntry[];
  symbols: Record<string, number>;
  source_map: [number, number][];
  size: number;
  state: CpuState;
  memory: number[] | null;
}

export interface SessionResponse {
  id: string;
  state: CpuState;
  memory: number[];
}

export interface StateAndMemory {
  state: CpuState;
  memory: number[];
}

export interface StepResponse {
  records: StepRecord[];
  state: CpuState;
}

export interface RunResponse {
  reason: StopReason;
  steps: number;
  records: StepRecord[];
  state: CpuState;
  memory_patch?: [number, number][];
  memory?: number[];
}

export interface StepBackResponse {
  undone: number;
  memory_patch: [number, number][];
  history_left: number;
  state: CpuState;
}

export interface SampleProgram {
  id: string;
  title: string;
  summary: string;
  source: string;
}
