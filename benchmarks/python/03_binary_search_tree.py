# Benchmark 3: Binary Search Tree — insert, search, in-order traversal
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass
class BSTNode:
    val: int
    left: Optional['BSTNode'] = None
    right: Optional['BSTNode'] = None


def bst_insert(tree: Optional[BSTNode], n: int) -> BSTNode:
    if tree is None:
        return BSTNode(val=n)
    if n < tree.val:
        return BSTNode(val=tree.val, left=bst_insert(tree.left, n), right=tree.right)
    elif n == tree.val:
        return tree
    else:
        return BSTNode(val=tree.val, left=tree.left, right=bst_insert(tree.right, n))


def bst_search(tree: Optional[BSTNode], n: int) -> bool:
    if tree is None:
        return False
    if n == tree.val:
        return True
    elif n < tree.val:
        return bst_search(tree.left, n)
    else:
        return bst_search(tree.right, n)


def bst_inorder(tree: Optional[BSTNode]) -> list[int]:
    if tree is None:
        return []
    return bst_inorder(tree.left) + [tree.val] + bst_inorder(tree.right)


def bst_from_list(nums: list[int]) -> Optional[BSTNode]:
    tree = None
    for n in nums:
        tree = bst_insert(tree, n)
    return tree


tree = bst_from_list([5, 3, 7, 1, 4, 6, 8, 2])
print(bst_inorder(tree))
print(bst_search(tree, 4))
print(bst_search(tree, 9))
