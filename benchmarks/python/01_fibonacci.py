# Benchmark 1: Fibonacci sequence (recursive + iterative)

def fib_rec(n: int) -> int:
    if n == 0:
        return 0
    elif n == 1:
        return 1
    else:
        return fib_rec(n - 1) + fib_rec(n - 2)


def fib_iter(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def fib_list(n: int) -> list[int]:
    return [fib_iter(i) for i in range(n)]


result = fib_list(10)
print(result)
print(fib_rec(10))
print(fib_iter(20))
