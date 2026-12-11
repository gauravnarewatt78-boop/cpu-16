; Multiplication by repeated addition
; R0 = A * B computed with a loop of ADDs, then checked against MUL.

        .equ A, 123
        .equ B, 45

        MOV  R1, #A          ; multiplicand
        MOV  R2, #B          ; loop counter
        MOV  R0, #0          ; product
        CMP  R2, #0
        JZ   done            ; anything * 0 = 0
loop:   ADD  R0, R1          ; product += A
        DEC  R2              ; Z becomes 1 when the counter reaches 0
        JNZ  loop
done:   OUT  R0              ; 123 * 45 = 5535

; Check against the hardware multiplier.
        MOV  R3, #A
        MUL  R3, #B
        CMP  R0, R3          ; Z=1 if both methods agree
        JNZ  mismatch
        MOV  R7, #1          ; 1 = results agree
        OUT  R7
        HALT
mismatch:
        MOV  R7, #0
        OUT  R7
        HALT
