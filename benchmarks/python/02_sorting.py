# Benchmark 2: Merge sort

def merge_sorted(a: list[int], b: list[int]) -> list[int]:
    if not a:
        return b
    if not b:
        return a
    if a[0] <= b[0]:
        return [a[0]] + merge_sorted(a[1:], b)
    else:
        return [b[0]] + merge_sorted(a, b[1:])


def split_list(lst: list[int]) -> tuple[list[int], list[int]]:
    left, right = [], []
    for i, x in enumerate(lst):
        if i % 2 == 0:
            left.append(x)
        else:
            right.append(x)
    return left, right


def merge_sort(lst: list[int]) -> list[int]:
    if len(lst) <= 1:
        return lst
    left, right = split_list(lst)
    return merge_sorted(merge_sort(left), merge_sort(right))


data = [5, 3, 8, 1, 9, 2, 7, 4, 6]
print(merge_sort(data))
