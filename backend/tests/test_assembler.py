"""Assembler: syntax, labels, directives, encoding and error reporting."""

import pytest

from cpu16.assembler import AssemblyError, assemble, assemble_or_raise


def words(src):
    return assemble_or_raise(src).image


def errors(src):
    result = assemble(src)
    assert not result.ok
    return [(e.line, e.message) for e in result.errors]


def first_error(src):
    return errors(src)[0][1]


# -- encoding ---------------------------------------------------------------- #
def test_documented_encodings():
    assert words("ADD R1, R2") == [0x20A0]
    assert words("MOV R0, #5") == [0x0801, 5]
    assert words("LOAD R3, [0x0100]") == [0x0D82, 0x0100]
    assert words("STORE [R2+3], R1") == [0x10A4, 3]
    assert words("PUSH R4") == [0x1600]
    assert words("RET") == [0x7C00]
    assert words("HALT") == [0x0000]


@pytest.mark.parametrize("literal, value", [
    ("42", 42), ("0x2A", 42), ("0X2a", 42), ("0b101010", 42), ("1_000", 1000), ("0xFF_FF", 0xFFFF),
    ("'A'", 65), ("'\\n'", 10), ("'\\''", 39), ("';'", 59), ("-1", 0xFFFF), ("-32768", 0x8000),
    ("65535", 0xFFFF), ("--3", 3), ("10-3+1", 8),
])
def test_number_formats(literal, value):
    assert words(f"MOV R0, #{literal}")[1] == value


def test_case_insensitive_mnemonics_and_registers_but_case_sensitive_labels():
    assert words("add r1, R2\nAdD R1, r2") == [0x20A0, 0x20A0]
    assert errors("Loop: NOP\nJMP loop")[0][1] == "undefined symbol 'loop'"


def test_comments_and_blank_lines():
    assert words("; header\n\n   NOP ; trailing\n\t; indented\nHALT") == [0x0400, 0]


def test_tabs_as_separators():
    assert words("loop:\tADD\tR1,\tR2") == [0x20A0]


# -- labels ------------------------------------------------------------------ #
def test_forward_and_backward_labels():
    result = assemble_or_raise("start: JMP end\nmid: NOP\nend: JMP start")
    assert result.symbols == {"start": 0, "mid": 2, "end": 3}
    assert result.image == [0x6001, 3, 0x0400, 0x6001, 0]


def test_label_on_its_own_line_and_multiple_labels():
    result = assemble_or_raise("a:\nb: c: NOP\nd:")
    assert result.symbols == {"a": 0, "b": 0, "c": 0, "d": 1}


def test_label_arithmetic():
    assert words("MOV R1, #tbl+2\nHALT\ntbl: .word 1,2,3") == [0x0881, 5, 0, 1, 2, 3]


def test_labels_in_memory_operands():
    assert words("LOAD R1, [v]\nLOAD R2, [R3+v]\nv: .word 7")[:4] == [0x0C82, 4, 0x0D34, 4]


def test_duplicate_label():
    assert errors("x: NOP\nx: NOP") == [(2, "'x' is already defined on line 1")]


@pytest.mark.parametrize("name", ["R1", "r3", "ADD", "halt", "SP"])
def test_reserved_label_names(name):
    assert "reserved word" in first_error(f"{name}: NOP")


# -- directives -------------------------------------------------------------- #
def test_org_word_space():
    result = assemble_or_raise(".org 4\nNOP\n.space 2\nv: .word 0xAAAA, 'B', v")
    assert result.image == [0, 0, 0, 0, 0x0400, 0, 0, 0xAAAA, 66, 7]
    assert result.symbols["v"] == 7


def test_equ_constants():
    result = assemble_or_raise(".equ SIZE, 10\n.equ LAST, SIZE-1\nMOV R1, #LAST")
    assert result.image == [0x0881, 9] and result.symbols["SIZE"] == 10


def test_org_rejects_forward_reference():
    assert "must be defined earlier" in first_error(".org later\nlater: NOP")


def test_overlapping_org_regions():
    assert "address 0x0001 is already used by line 2" in first_error("NOP\nNOP\n.org 1\nHALT")


def test_unknown_directive():
    assert "unknown directive" in first_error(".bytes 1")


# -- errors ------------------------------------------------------------------ #
@pytest.mark.parametrize("src, message", [
    ("FOO R1", "unknown instruction 'FOO'"),
    ("ADD R1", "ADD takes 2 operands (ADD Rd, Rs|#imm), got 1"),
    ("HALT R1", "HALT takes 0 operands (HALT), got 1"),
    ("MOV R8, #1", "unknown register 'R8' (registers are R0-R7)"),
    ("MOV SP, #1", "SP cannot be used as an operand"),
    ("ADD R1, 5", "immediate values need a '#'"),
    ("ADD R1, [R2]", "ADD works on registers only"),
    ("ADD #1, R1", "ADD's first operand must be a register"),
    ("LOAD R1, R2", "LOAD needs a memory operand"),
    ("LOAD R1, #5", "LOAD needs a memory operand"),
    ("STORE R1, [0x10]", "operands are reversed"),
    ("JMP [0x10]", "not a memory operand"),
    ("SHL R1, #16", "shift count 16 is out of range (0..15)"),
    ("MOV R1, #65536", "immediate 65536 is out of range"),
    ("MOV R1, #-32769", "immediate -32769 is out of range"),
    ("LOAD R1, [0x10000]", "address 65536 is out of range"),
    ("JMP -1", "jump target -1 is out of range"),
    ("LOAD R1, [R2 R3]", "expected '+' or '-' after the register"),
    ("LOAD R1, [R2+R3]", "register 'R3' cannot be used inside an expression"),
    ("LOAD R1, [0x10", "missing ']'"),
    ("LOAD R1, []", "empty memory operand"),
    ("ADD R1, ", "empty operand"),
    ("MOV R1, #5+", "expression ends with an operator"),
    ("MOV R1, #5 6", "missing '+' or '-' between values"),
    ("MOV R1, #$5", "unexpected '$5'"),
    ("MOV R1, #'\\q'", "unknown escape"),
    (".word 70000", "value 70000 is out of range"),
    ("JMP nowhere", "undefined symbol 'nowhere'"),
])
def test_error_messages(src, message):
    assert message in first_error(src)


def test_all_errors_are_reported_with_line_and_column():
    result = assemble("NOP\nFOO\n  ADD R1, 5\nJMP nowhere")
    assert [(e.line, e.column) for e in result.errors] == [(2, 1), (3, 11), (4, 5)]


def test_assemble_or_raise():
    with pytest.raises(AssemblyError) as exc:
        assemble_or_raise("FOO")
    assert exc.value.errors[0].line == 1


def test_program_larger_than_address_space():
    assert "address space" in first_error(".org 0xFFFF\nMOV R1, #1")


# -- listing / source map ---------------------------------------------------- #
def test_listing_and_source_map():
    result = assemble_or_raise("; comment\nstart: MOV R1, #1\n  HALT\nv: .word 5, 6")
    assert result.source_map == {0: 2, 2: 3, 3: 4}
    assert [(e.line, e.address, e.words) for e in result.listing] == [
        (2, 0, [0x0881, 1]), (3, 2, [0]), (4, 3, [5, 6]),
    ]


def test_empty_program():
    result = assemble_or_raise("; nothing here\n")
    assert result.image == [] and result.listing == []
