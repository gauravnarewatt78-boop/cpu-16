"""CPU-16: a from-scratch 16-bit educational processor emulator."""

from .cpu import CPU, CPUStatus, DecodedInstruction, MachineConfig, RunResult, StopReason
from .faults import CPUFault, EmulatorError, FaultCode

__all__ = [
    "CPU", "CPUStatus", "DecodedInstruction", "MachineConfig", "RunResult", "StopReason",
    "CPUFault", "EmulatorError", "FaultCode",
]
