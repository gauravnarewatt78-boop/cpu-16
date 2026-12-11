import pytest

from cpu16.isa import (
    BY_MNEMONIC, SPECS, Form, Mode, Opcode, encode_word, instruction_length, split_word, to_signed, to_word,
)


def test_every_opcode_has_a_spec_with_matching_mnemonic():
    assert set(SPECS) == set(Opcode)
    for op, spec in SPECS.items():
        assert spec.opcode is op and spec.mnemonic == op.name


def test_mnemonics_are_unique():
    assert len(BY_MNEMONIC) == len(SPECS)


def test_opcodes_fit_in_six_bits():
    assert all(0 <= op <= 0x3F for op in Opcode)


def test_halt_is_opcode_zero_so_cleared_memory_halts():
    assert Opcode.HALT == 0 and encode_word(Opcode.HALT) == 0x0000


# Examples from docs/ARCHITECTURE.md section 6
@pytest.mark.parametrize("fields, word", [
    ((Opcode.ADD, 1, 2, Mode.REG), 0x20A0),
    ((Opcode.MOV, 0, 0, Mode.IMM), 0x0801),
    ((Opcode.CMP, 5, 0, Mode.IMM), 0x3A81),
    ((Opcode.LOAD, 3, 0, Mode.DIRECT), 0x0D82),
    ((Opcode.STORE, 1, 2, Mode.INDEXED), 0x10A4),
    ((Opcode.PUSH, 4, 0, Mode.REG), 0x1600),
    ((Opcode.JZ, 0, 0, Mode.IMM), 0x6401),
    ((Opcode.RET, 0, 0, Mode.REG), 0x7C00),
])
def test_documented_encodings(fields, word):
    assert encode_word(*fields) == word
    assert split_word(word) == tuple(int(f) for f in fields)


def test_encode_split_round_trip_for_every_field_combination():
    for op in range(64):
        for rd in range(8):
            for rs in range(8):
                for mode in range(16):
                    assert split_word(encode_word(op, rd, rs, mode)) == (op, rd, rs, mode)


@pytest.mark.parametrize("args", [(64, 0, 0, 0), (0, 8, 0, 0), (0, 0, 8, 0), (0, 0, 0, 16), (-1, 0, 0, 0)])
def test_encode_rejects_out_of_range_fields(args):
    with pytest.raises(ValueError):
        encode_word(*args)


def test_signed_conversion():
    assert to_signed(0x7FFF) == 32767
    assert to_signed(0x8000) == -32768
    assert to_signed(0xFFFF) == -1
    assert to_word(-1) == 0xFFFF and to_word(0x1_0005) == 5


def test_instruction_length_by_mode():
    assert [instruction_length(m) for m in Mode] == [1, 2, 2, 1, 2]


def test_form_mode_rules():
    assert SPECS[Opcode.LOAD].modes == {Mode.DIRECT, Mode.INDIRECT, Mode.INDEXED}
    assert SPECS[Opcode.ADD].modes == {Mode.REG, Mode.IMM}
    assert SPECS[Opcode.JMP].form is Form.TARGET
    assert SPECS[Opcode.HALT].modes == {Mode.REG}
