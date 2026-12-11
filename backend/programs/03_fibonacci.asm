; Fibonacci sequence
; Prints the first N Fibonacci numbers and stores them in an array
; (look at the "fib" label in the memory view as it fills in).

        .equ N, 15

        MOV  R0, #0          ; F(i)
        MOV  R1, #1          ; F(i+1)
        MOV  R2, #N          ; how many numbers are left
        MOV  R3, #fib        ; pointer into the array
loop:   OUT  R0
        STORE [R3], R0       ; fib[i] = F(i)
        INC  R3
        MOV  R4, R0
        ADD  R4, R1          ; F(i+2) = F(i) + F(i+1)
        MOV  R0, R1
        MOV  R1, R4
        DEC  R2
        JNZ  loop
        HALT

fib:    .space N
