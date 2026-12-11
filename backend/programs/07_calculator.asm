; A simple calculator
; Works through a table of jobs (operation, a, b), dispatches on the
; operation code to a subroutine, and prints each result.
; Division by zero is caught in software and prints the error code 0xEEEE.

        .equ OP_END, 0
        .equ OP_ADD, 1
        .equ OP_SUB, 2
        .equ OP_MUL, 3
        .equ OP_DIV, 4
        .equ OP_MOD, 5
        .equ ERROR, 0xEEEE

        MOV  R6, #jobs       ; R6 points at the current job
next:   LOAD R5, [R6]        ; operation code
        CMP  R5, #OP_END
        JZ   finished
        LOAD R1, [R6+1]      ; a
        LOAD R2, [R6+2]      ; b
        CMP  R5, #OP_ADD
        JZ   do_add
        CMP  R5, #OP_SUB
        JZ   do_sub
        CMP  R5, #OP_MUL
        JZ   do_mul
        CMP  R5, #OP_DIV
        JZ   do_div
        CMP  R5, #OP_MOD
        JZ   do_mod
        MOV  R0, #ERROR      ; unknown operation
        JMP  show
do_add: CALL add_fn
        JMP  show
do_sub: CALL sub_fn
        JMP  show
do_mul: CALL mul_fn
        JMP  show
do_div: CALL div_fn
        JMP  show
do_mod: CALL mod_fn
show:   OUT  R0
        ADD  R6, #3          ; next job
        JMP  next
finished:
        HALT

; Each subroutine: R0 <- R1 (op) R2
add_fn: MOV  R0, R1
        ADD  R0, R2
        RET
sub_fn: MOV  R0, R1
        SUB  R0, R2
        RET
mul_fn: MOV  R0, R1
        MUL  R0, R2
        RET
div_fn: CMP  R2, #0
        JZ   div_error       ; avoid the DIVIDE_BY_ZERO fault
        MOV  R0, R1
        DIV  R0, R2
        RET
mod_fn: CMP  R2, #0
        JZ   div_error
        MOV  R0, R1
        DIV  R0, R2          ; q = a / b
        MUL  R0, R2          ; q * b
        MOV  R3, R1
        SUB  R3, R0          ; a - q*b
        MOV  R0, R3
        RET
div_error:
        MOV  R0, #ERROR
        RET

jobs:   .word OP_ADD, 1234, 4321     ; 5555
        .word OP_SUB, 100, 58        ; 42
        .word OP_MUL, 25, 40         ; 1000
        .word OP_DIV, 1000, 7        ; 142
        .word OP_MOD, 1000, 7        ; 6
        .word OP_DIV, 5, 0           ; error 0xEEEE
        .word OP_END
