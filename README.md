# AIR — AI-Optimized Representation Language

AIR is an experimental programming language designed for **LLM code generation**, not human readability. Every design decision is grounded in how transformer-based models process tokens: operator-first prefix notation, pattern matching as primary control flow, explicit effect blocks, and structural typing.

The central question: *can a language designed around how LLMs think produce more accurate generated code?*

---

## Quick Start

```bash
python interpreter.py your_program.air   # run a file
python interpreter.py                    # start the REPL
```

**Requirements:** Python 3.10+, no dependencies.

---

## Language at a Glance (v2)

```air
; Functions
(fn factorial [n]
  (? n
    [0 1]
    [_ (* n (factorial (- n 1)))]))

; let...in expression form
(let x 5
     y (* x 2)
 in (println (x + y)))

; Infix sugar — one operator per paren pair
(fn abs-val [n]
  (? (n < 0) [true (neg n)] [false n]))

; Lambda shorthand
(let squares (map [1 2 3 4 5] (f [x] (* x x))))
(println squares)

; Threading macro
(let result
  (-> "hello world foo bar foo"
    (str-split " ")
    (filter (f [w] (> (str-len w) 3)))
    unique)
 in (println result))

; Dict type
(let freq
  (fold ["a" "b" "a" "c" "a"] (dict) (f [acc w]
    (let cur (dict-get-or acc w 0)
     in (dict-set acc w (cur + 1)))))
 in (println (get freq "a")))

; Pattern matching with guards
(fn classify [n]
  (? n
    [0            "zero"]
    [n when (n > 0) "positive"]
    [_            "negative"]))

; Result/Option types — no exceptions
(fn safe-div [a b]
  (? (= b 0)
    [true  (err "division by zero")]
    [false (ok (/ a b))]))

; Monadic chaining
(fn compute [a b c]
  (with-ok [x (safe-div a b)
            y (safe-div x c)]
    (ok (sqrt y))))

(println (compute 100.0 4.0 25.0))
```

---

## Core Design Decisions

| Decision | Rationale |
|---|---|
| Prefix notation `(op a b)` | Operator is always the first token — model knows the computation schema before arguments |
| Pattern matching as primary control | Flat, exhaustive arms; no "dangling else"; each arm is self-contained |
| Immutable values + explicit `(effect! :io ...)` | Eliminates aliasing tracking; side-effect locations are scannable |
| Result/Option instead of exceptions | Error paths are explicit; `with-ok` chains cleanly |
| `dict` as first-class type | Eliminates simulating maps with lists of pairs |
| Infix sugar `(a + b)` | One operator per paren — saves tokens without adding precedence rules |
| Structural `shape` types | Records map directly to structs; no nominal type lookups needed |
| Keywords for field access `:field` | Self-documenting at call site; reduces transposition errors |

---

## v2 Features (vs v1)

v1 benchmarked at **1.64× more tokens than equivalent Python**. v2 addresses the structural overhead:

| Feature | v1 | v2 |
|---|---|---|
| Match short form | `(match x [p => r])` | `(? x [p r])` |
| Lambda short form | `(\ [(x :i64)] :i64 body)` | `(f [x] body)` |
| Let binding | Statement only | `(let x v in body)` expression form |
| Binary ops | Prefix only | Infix sugar `(a + b)` |
| Threading | — | `(-> val f1 (f2 arg) f3)` |
| Result chaining | Manual `chain-results` | `(with-ok [x expr] body)` |
| Guard patterns | — | `[pat when guard result]` |
| Hash map | Simulated with lists | `(dict :k v ...)` native type |
| Type annotations | Mandatory | Optional |

**Measured token reductions on rewritten benchmarks:**

| Benchmark | v1 tokens | v2 tokens | Reduction |
|---|---|---|---|
| Word frequency (dict-heavy) | 309 | 122 | **61%** |
| Lexer state machine | 589 | 351 | **40%** |

---

## Syntax Reference

### Binding
```air
(let name value)                      ; statement (v1 compat)
(let name value in body)              ; expression — single binding
(let n1 v1  n2 v2 in body)           ; multi-binding (sequential)
(let [a b] some-list in body)         ; list destructuring
```

### Functions
```air
(fn name [param1 param2] body)
(fn name [(p1 :type) (p2 :type)] :ret-type body)
(f [x y] body)                        ; lambda shorthand
(\ [(x :type)] :ret-type body)        ; lambda long form
```

### Pattern Matching
```air
(? expr
  [literal    result]
  [_          default])

; With guards
(? n
  [n when (n > 0) "positive"]
  [_              "other"])

; Destructuring
(? result
  [(:ok v)  (process v)]
  [(:err e) (handle e)])

(? shape-val
  [(Person :name n :age a) (greet n a)]
  [_                        "unknown"])
```

### Collections
```air
[1 2 3 4]                             ; list literal
(dict :key1 val1 :key2 val2)          ; dict literal
(dict)                                ; empty dict
```

### Threading & Chaining
```air
(-> value
  (map (f [x] (* x x)))
  (filter (f [x] (x > 10)))
  (fold 0 +))

(with-ok [x (may-fail a)
          y (may-fail2 x)]
  (ok (process y)))
```

### Shapes (Records)
```air
(shape Point [x :f64] [y :f64])

(Point :x 1.0 :y 2.0)                ; keyword construction
(Point 1.0 2.0)                       ; positional construction
(get p :x)                            ; field access
```

---

## Built-in Functions

**List:** `map filter fold head tail cons append len empty? nth take drop reverse sort sort-by any all count find unique zip enumerate flatten concat`

**Dict:** `dict-set dict-get dict-get-or dict-has? dict-remove dict-update dict-merge dict-size dict-filter dict-map dict-from-pairs dict-to-pairs`

**String:** `str-concat str-len str-split str-join str-contains str-at str-slice str-upper str-lower str-trim str-replace str-index str-starts-with? str-ends-with? str-repeat`

**Char predicates:** `digit? alpha? alnum? whitespace? upper? lower? char-code code-char`

**Math:** `+ - * / mod pow abs neg max min floor ceil round sqrt log sin cos`

**Result/Option:** `ok err some none unwrap unwrap-or ok? err? some? none? result-map option-map with-ok`

**I/O:** `println print read-line`

---

## Benchmarks

Eight non-trivial programs in `benchmarks/air/` with Python equivalents in `benchmarks/python/`:

| # | Program | Key features exercised |
|---|---|---|
| 01 | Fibonacci (recursive + iterative) | Pattern matching, tail calls |
| 02 | Merge sort | Higher-order functions, recursion |
| 03 | Binary search tree | Shapes, structural immutable update |
| 04 | Word frequency | Dict type, fold, threading |
| 05 | Matrix operations | Nested lists, map/fold |
| 06 | Lexer state machine | Char predicates, guards, shapes |
| 07 | Graph BFS | Dict for adjacency, queue simulation |
| 08 | Result/Option pipeline | with-ok, error propagation |

Run all benchmarks:
```bash
for f in benchmarks/air/*.air; do echo "=== $f ==="; python interpreter.py "$f"; done
```

---

## Project Status

| Component | Status |
|---|---|
| Tree-walking interpreter | Complete |
| v2 syntax | Complete |
| REPL | Working |
| Type checking | Not started |
| Type inference (HM) | Not started |
| Generics / parametric types | Not started |
| C transpiler | Not started |
| Empirical LLM accuracy test | Planned |

### Known gaps

- **No generics** — `(fn insert [(tree :any)] :any ...)` is the workaround; parametric types `(Tree a)` are not yet implemented
- **No type enforcement** — annotations are parsed and ignored; no type errors at compile time
- **No module system** — `(module ...)` and `(use ...)` are parsed as no-ops
- **Mutual tail calls** — only self-recursion is trampolined; mutual recursion can stack-overflow on deep inputs

---

## Files

```
interpreter.py          Core tree-walking interpreter (v2)
SPEC.md                 Language specification v1
SPEC_V2.md              Language specification v2 (revised after benchmarking)
REPORT.md               Benchmark analysis and token comparison vs Python
REFLECTION.md           Post-implementation design retrospective
benchmarks/
  air/                  AIR benchmark programs (v1 and v2 variants)
  python/               Equivalent Python programs
```
