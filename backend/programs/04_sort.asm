; Sorting an array (bubble sort)
; Sorts unsigned words in place, then prints them in order.
; Each pass swaps neighbours that are out of order, until a pass makes no swaps.

        .equ LEN, 8

outer:  MOV  R6, #0          ; R6 = 1 if this pass swapped anything
        MOV  R1, #array      ; R1 points at array[i]
        MOV  R2, #LEN-1      ; comparisons per pass
inner:  LOAD R3, [R1]        ; a = array[i]
        LOAD R4, [R1+1]      ; b = array[i+1]
        CMP  R4, R3          ; b - a sets C (borrow) when b < a
        JNC  in_order
        STORE [R1], R4       ; swap
        STORE [R1+1], R3
        MOV  R6, #1
in_order:
        INC  R1
        DEC  R2
        JNZ  inner
        CMP  R6, #0
        JNZ  outer           ; something moved: do another pass

; Print the sorted array.
        MOV  R1, #array
        MOV  R2, #LEN
print:  LOAD R0, [R1]
        OUT  R0
        INC  R1
        DEC  R2
        JNZ  print
        HALT

array:  .word 42, 7, 300, 15, 99, 1, 64, 23
