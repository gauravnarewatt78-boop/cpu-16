; Stack operations
; 1) Reverses an array by pushing every element and popping them back.
; 2) Computes 5! with a recursive subroutine. Each call pushes a return
;    address and the saved R1; watch SP and the stack region in memory.

        .equ LEN, 5

        MOV  R1, #list
        MOV  R2, #LEN
push_loop:
        LOAD R0, [R1]
        PUSH R0              ; SP moves down one word per push
        INC  R1
        DEC  R2
        JNZ  push_loop

        MOV  R1, #list
        MOV  R2, #LEN
pop_loop:
        POP  R0              ; last in, first out
        STORE [R1], R0
        OUT  R0              ; 50, 40, 30, 20, 10
        INC  R1
        DEC  R2
        JNZ  pop_loop

        MOV  R1, #5
        CALL fact
        OUT  R0              ; 5! = 120
        HALT

; fact: R0 <- R1!   (recursive; preserves R1)
fact:   CMP  R1, #2
        JC   base            ; R1 < 2: 0! = 1! = 1
        PUSH R1              ; save n
        DEC  R1
        CALL fact            ; R0 = (n-1)!
        POP  R1              ; restore n
        MUL  R0, R1          ; R0 = n * (n-1)!
        RET
base:   MOV  R0, #1
        RET

list:   .word 10, 20, 30, 40, 50
