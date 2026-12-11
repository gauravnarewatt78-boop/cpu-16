; Addition and subtraction
; Shows ADD, SUB, INC and how each one sets the Z, C, N and V flags.
; Watch the FLAGS register after every instruction.

        MOV  R0, #1200
        MOV  R1, #345
        ADD  R0, R1          ; 1200 + 345 = 1545          (no flags)
        OUT  R0

        SUB  R0, #2000       ; 1545 - 2000 = -455         N=1, C=1 (borrow)
        OUT  R0              ; prints 0xFE39 = 65081 unsigned = -455 signed

        MOV  R2, #0x7FFF     ; largest positive signed value (+32767)
        INC  R2              ; +32767 + 1 wraps to -32768: V=1 (signed overflow), N=1
        OUT  R2

        MOV  R3, #0xFFFF     ; 65535 unsigned, -1 signed
        ADD  R3, #1          ; result 0: Z=1, and C=1 (unsigned carry out)
        OUT  R3

; 32-bit addition built from 16-bit halves, using the carry flag:
; 0x0001_FFFF + 1 = 0x0002_0000
        MOV  R4, #0xFFFF     ; low half of A
        MOV  R5, #0x0001     ; high half of A
        ADD  R4, #1          ; add to the low half; C=1 if it overflowed
        JNC  no_carry
        INC  R5              ; propagate the carry into the high half
no_carry:
        OUT  R5              ; high half: 2
        OUT  R4              ; low half:  0
        HALT
