# Benchmark 5: Matrix operations — transpose, multiply, dot product

Matrix = list[list[float]]


def mat_transpose(mat: Matrix) -> Matrix:
    rows, cols = len(mat), len(mat[0])
    return [[mat[r][c] for r in range(rows)] for c in range(cols)]


def dot_product(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def mat_multiply(a: Matrix, b: Matrix) -> Matrix:
    bt = mat_transpose(b)
    return [[dot_product(row_a, col_b) for col_b in bt] for row_a in a]


m1 = [[1.0, 2.0], [3.0, 4.0]]
m2 = [[5.0, 6.0], [7.0, 8.0]]
print(mat_multiply(m1, m2))
print(mat_transpose(m1))
