import type {
  AssembleResponse, CpuState, RunResponse, SessionResponse, StateAndMemory, StepResponse, SampleProgram, StepBackResponse } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the emulator server. Is it running? (cd backend && .venv/bin/python -m api)");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  createSession: (memory_size: number, stack_size: number) =>
    call<SessionResponse>("POST", "/sessions", { memory_size, stack_size }),
  state: (id: string) => call<CpuState>("GET", `/sessions/${id}/state`),
  assemble: (id: string, source: string) => call<AssembleResponse>("POST", `/sessions/${id}/assemble`, { source }),
  step: (id: string, count = 1) => call<StepResponse>("POST", `/sessions/${id}/step`, { count }),
  run: (id: string, max_steps: number, breakpoints: number[], resume = true) =>
    call<RunResponse>("POST", `/sessions/${id}/run`, { max_steps, breakpoints, resume }),
  stepBack: (id: string, count = 1) => call<StepBackResponse>("POST", `/sessions/${id}/step_back`, { count }),
  programs: () => call<SampleProgram[]>("GET", "/programs"),
  reset: (id: string) => call<StateAndMemory>("POST", `/sessions/${id}/reset`),
  configure: (id: string, memory_size: number, stack_size: number) =>
    call<StateAndMemory>("POST", `/sessions/${id}/config`, { memory_size, stack_size }),
};
