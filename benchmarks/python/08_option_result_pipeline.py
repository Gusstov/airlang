# Benchmark 8: Option/Result chaining — safe computation pipeline
from __future__ import annotations
from dataclasses import dataclass
from typing import TypeVar, Callable, Generic

T = TypeVar('T')
E = TypeVar('E')


@dataclass
class Ok(Generic[T]):
    value: T
    def __repr__(self): return f"(:ok {self.value!r})"

@dataclass
class Err(Generic[E]):
    value: E
    def __repr__(self): return f"(:err {self.value!r})"

Result = Ok[T] | Err[E]


def safe_div(a: float, b: float) -> Result:
    if b == 0.0:
        return Err("division by zero")
    return Ok(a / b)


def safe_sqrt(x: float) -> Result:
    if x < 0.0:
        return Err("negative sqrt")
    return Ok(x)  # simplified


def chain_results(r: Result, f: Callable) -> Result:
    if isinstance(r, Err):
        return r
    return f(r.value)


def compute(a: float, b: float, c: float) -> Result:
    return chain_results(
        safe_div(a, b),
        lambda x: chain_results(
            safe_div(x, c),
            lambda y: safe_sqrt(y)
        )
    )


print(compute(100.0, 4.0, 5.0))
print(compute(100.0, 0.0, 5.0))
print(compute(100.0, 4.0, 0.0))


def process_list(nums: list[float], divisor: float) -> list[Result]:
    return [safe_div(n, divisor) for n in nums]


print(process_list([10.0, 20.0, 30.0], 3.0))
print(process_list([10.0, 20.0, 30.0], 0.0))
