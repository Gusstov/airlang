# Benchmark 7: Breadth-first search on an adjacency list graph
from collections import deque


def bfs(graph: list[list[int]], start: int) -> list[int]:
    visited = set()
    queue = deque([start])
    order = []
    while queue:
        node = queue.popleft()
        if node in visited:
            continue
        visited.add(node)
        order.append(node)
        for neighbor in graph[node]:
            if neighbor not in visited:
                queue.append(neighbor)
    return order


# Graph: 0->[1,2], 1->[0,3,4], 2->[0,4], 3->[1], 4->[1,2]
graph = [[1, 2], [0, 3, 4], [0, 4], [1], [1, 2]]
print(bfs(graph, 0))
