"""Strict instruction decoding and the disassembler."""

import pytest

from cpu16 import CPUFault, FaultCode
from cpu16.assembler import assemble_or_raise
from cpu16.decoder import decode_word, disassemble_at
from cpu16.isa import SPECS, Form, Mode, Opcode, encode_word


def illegal(word):
    with pytest.raises(CPUFault) as exc:
        decode_word(word)
    assert exc.value.code is FaultCode.ILLEGAL_INSTRUCTION
    return exc.value.message


@pytest.mark.parametrize("word, why", [
    (encode_word(0x07), "undefined opcode"),
    (encode_word(0x3F), "undefined opcode"),
    (encode_word(Opcode.ADD, 1, 0, 5), "reserved addressing mode"),
    (encode_word(Opcode.ADD, 1, 0, Mode.DIRECT), "does not accept direct"),
    (encode_word(Opcode.LOAD, 1, 0, Mode.IMM), "does not accept immediate"),
    (encode_word(Opcode.LOAD, 1, 2, Mode.REG), "does not accept register"),
    (encode_word(Opcode.HALT, 1, 0, 0), "RD field"),
    (encode_word(Opcode.JMP, 3, 0, Mode.IMM), "RD field"),
    (encode_word(Opcode.ADD, 1, 2, Mode.IMM), "RS field"),
    (encode_word(Opcode.LOAD, 1, 2, Mode.DIRECT), "RS field"),
    (encode_word(Opcode.INC, 1, 2, 0), "RS field"),
    (encode_word(Opcode.RET, 0, 1, 0), "RS field"),
])
def test_strict_decoding_rejects(word, why):
    assert why in illegal(word)


def test_every_legal_word_decodes_and_every_other_word_is_rejected():
    legal = 0
    for word in range(65536):
        try:
            spec, mode, rd, rs = decode_word(word)
        except CPUFault:
            continue
        legal += 1
        assert mode in spec.modes
    # Count legal encodings directly from the ISA tables.
    expected = 0
    for spec in SPECS.values():
        for mode in spec.modes:
            rd_choices = 8 if spec.form in (Form.REG, Form.REG_SRC, Form.REG_MEM, Form.MEM_REG) else 1
            rs_used = spec.form in (Form.REG_SRC, Form.REG_MEM, Form.MEM_REG, Form.TARGET) and \
                mode in (Mode.REG, Mode.INDIRECT, Mode.INDEXED)
            expected += rd_choices * (8 if rs_used else 1)
    assert legal == expected


PROGRAM = """\
HALT
NOP
MOV R1, R2
MOV R3, #42
MOV R4, #0xBEEF
LOAD R1, [0x0100]
LOAD R2, [R3]
LOAD R5, [R6+4]
LOAD R5, [R6-2]
STORE [0x0200], R7
STORE [R1], R0
STORE [R2+10], R3
PUSH R4
POP R5
ADD R0, R1
SUB R2, #7
MUL R3, R4
DIV R5, #3
INC R6
DEC R7
CMP R0, #100
AND R1, #0x0F0F
OR R2, R3
XOR R4, R4
NOT R5
SHL R6, #3
SHR R7, R0
JMP 0x0010
JZ 0x0020
JNZ R3
JC 0x0030
JNC 0x0040
JN 0x0050
CALL 0x0060
CALL R2
RET
OUT R1
"""


def test_disassembler_round_trips_assembler_output():
    image = assemble_or_raise(PROGRAM).image
    texts, addr = [], 0
    while addr < len(image):
        text, n = disassemble_at(lambda a: image[a], addr)
        texts.append(text)
        addr += n
    assert texts == PROGRAM.splitlines()


def test_disassembler_shows_illegal_words_as_data():
    words = [encode_word(0x3F), 0x1234]
    assert disassemble_at(lambda a: words[a], 0) == (".word 0xFC00", 1)
