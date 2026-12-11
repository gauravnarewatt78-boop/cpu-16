; Looping and conditional branching
; Walks an array of signed numbers, counts the negatives, zeros and
; positives, and adds up the positive ones. Uses JZ, JN, JNZ and JMP.

        .equ LEN, 10

        MOV  R1, #data       ; pointer
        MOV  R2, #LEN        ; counter
        MOV  R3, #0          ; negatives
        MOV  R4, #0          ; zeros
        MOV  R5, #0          ; positives
        MOV  R6, #0          ; sum of positives
next:   LOAD R0, [R1]
        CMP  R0, #0          ; sets Z if zero, N if negative
        JZ   is_zero
        JN   is_neg
        INC  R5              ; positive
        ADD  R6, R0
        JMP  continue
is_zero:
        INC  R4
        JMP  continue
is_neg: INC  R3
continue:
        INC  R1
        DEC  R2
        JNZ  next

        OUT  R3              ; negatives: 3
        OUT  R4              ; zeros:     2
        OUT  R5              ; positives: 5
        OUT  R6              ; sum:       50
        HALT

data:   .word 5, -3, 0, 12, -8, 7, 0, -1, 20, 6
