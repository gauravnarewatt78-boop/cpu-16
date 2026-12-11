from cpu16 import CPU, MachineConfig
from cpu16.assembler import assemble_or_raise
from cpu16.isa import Flag


def run_asm(source: str, max_steps: int = 100_000, memory_size: int = 4096, stack_size: int = 256) -> CPU:
    """Assemble, load and run a program; return the CPU in its final state."""
    result = assemble_or_raise(source)
    cpu = CPU(MachineConfig(memory_size=memory_size, stack_size=stack_size))
    cpu.load_program(result.image)
    cpu.run(max_steps)
    return cpu


def load_asm(source: str, **config) -> CPU:
    cpu = CPU(MachineConfig(**config)) if config else CPU()
    cpu.load_program(assemble_or_raise(source).image)
    return cpu


def r(cpu: CPU, i: int) -> int:
    return cpu.regs.read(i)


def flags(cpu: CPU) -> str:
    """Set flags as a string in ZCNV order, e.g. 'ZC'."""
    return "".join(f.name for f in (Flag.Z, Flag.C, Flag.N, Flag.V) if cpu.regs.flags & f)
