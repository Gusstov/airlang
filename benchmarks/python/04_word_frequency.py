# Benchmark 4: Word frequency counter — pipeline of string operations

def count_words(text: str) -> list[tuple[str, int]]:
    words = text.split(" ")
    non_empty = [w for w in words if len(w) > 0]
    counts: dict[str, int] = {}
    for word in non_empty:
        counts[word] = counts.get(word, 0) + 1
    return list(counts.items())


def sort_by_count(pairs: list[tuple[str, int]]) -> list[tuple[str, int]]:
    return sorted(pairs, key=lambda p: -p[1])


text = "the cat sat on the mat the cat in the hat"
counts = count_words(text)
sorted_counts = sort_by_count(counts)
print(sorted_counts)
