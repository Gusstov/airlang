# AIR Language Specification v2.0
## AI-Optimized Representation Language — Revised

*Self-revision based on implementation experience and benchmark findings from v1.*

---

## What Changed from v1 and Why

| Change | v1 | v2 | Rationale |
|--------|----|----|-----------|
| Type annotations | Mandatory everywhere | Optional, opt-in | Cost 30%+ of total tokens with minimal benefit for AI generation |
| Let form | Statement: `(let n :t v)` | Expression: `(let n v in body)` | Eliminates implicit-seq hack; makes single-expression body real |
| Binary operators | Prefix only: `(+ a b)` | Infix sugar allowed: `a + b` | Saves 2 tokens per binary op; no precedence needed with match |
| Function shorthand | `fn` keyword | `fn` OR `f` | Hot path deserves short form |
| Pattern match | `match` | `?` OR `match` | Most common control form; short form cuts tokens |
| String destructure | No support | `(str-split s sep) as [h & t]` | Eliminates manual split/head/tail chains |
| Implicit seq | Hack in impl | Explicit: removed, use `let...in` | Spec-behavior alignment |

---

## Core Syntax v2

### Binding — `let...in` expression form

```air
; v1 (statement-style, required implicit seq)
(let x :i64 (+ 1 2))
(let y :i64 (* x 3))
y

; v2 (expression — single-expression body is now genuine)
(let x (+ 1 2) in
  (let y (* x 3) in
    y))
```

Short form for chaining:
```air
(let x (+ 1 2),
     y (* x 3)
  in y)
```

### Functions — shorter definitions

```air
; v2 full
(fn add [a b] (+ a b))

; v2 with type annotations (opt-in)
(fn add [(a :i64) (b :i64)] :i64 (+ a b))

; v2 lambda short form
(f [x] (* x x))
```

### Pattern matching — `?` short form

```air
; v1
(match n
  [0 => 0]
  [1 => 1]
  [_ => (+ (fib (- n 1)) (fib (- n 2)))])

; v2 short form
(? n
  [0 0]
  [1 1]
  [_ (+ (fib (- n 1)) (fib (- n 2)))])
```

`=>` is now optional — the pattern-result pair is just two consecutive items.

### Infix sugar for binary operators

```air
; v2 allows both
(+ a b)       ; prefix (still valid)
(a + b)       ; infix sugar (desugars to above)

; Common patterns
(x > 0)        ; desugars to (> x 0)
(a + b * c)    ; NOT allowed — no multi-infix to avoid precedence
```

Rule: only ONE binary op per paren pair. Nested ops require explicit parens.

### Shape declarations — structural, leaner

```air
; v1
(shape Person
  [name :str]
  [age :i64])

; v2 — inline field types optional
(shape Person [name age])           ; no type annotations
(shape Person [name:str age:i64])   ; with types (colon-attached, no space)
```

### Record construction — positional or keyword

```air
; v2 — positional (order = declaration order)
(Person "Alice" 30)

; v2 — keyword (always valid)
(Person :name "Alice" :age 30)
```

### Error handling — shorthand

```air
; v1 verbose
(match (safe-div a b)
  [(:ok v) => (match (safe-sqrt v)
    [(:ok r) => (ok r)]
    [(:err e) => (err e)])]
  [(:err e) => (err e)])

; v2 — monadic chain with >>= operator
(safe-div a b >>= safe-sqrt)

; v2 — with-ok form
(with-ok [x (safe-div a b)
          y (safe-sqrt x)]
  y)
```

---

## What v2 Keeps from v1

1. **Prefix notation for multi-arg calls** — still `(func :k1 v1 :k2 v2)` for >2 args
2. **Pattern matching as primary control** — no if/else
3. **Immutability + explicit effects** — `(effect! :io ...)` blocks
4. **Uniform `get` accessor** — `(get thing key)` for all collections
5. **Structural typing with shapes** — still the record system
6. **Result/Option types** — `ok`/`err`/`some`/`none`

---

## v2 Example: Fibonacci

```air
; v1 — 15 tokens for the recursive case
(fn fib-rec [(n :i64)] :i64
  (? n
    [0 0]
    [1 1]
    [_ (+ (fib-rec (- n 1)) (fib-rec (- n 2)))]))

; v2 saves ~4 tokens (no :i64 annotations, shorter match)
(fn fib [n]
  (? n
    [0 0]
    [1 1]
    [_ (+ (fib (- n 1)) (fib (- n 2)))]))
```

## v2 Example: Map-filter pipeline

```air
; v1
(fn process [(nums [:list :i64])] [:list :i64]
  (filter
    (map nums (\ [(x :i64)] :i64 (* x x)))
    (\ [(x :i64)] :bool (> x 10))))

; v2 — 30% fewer tokens
(fn process [nums]
  (filter
    (map nums (f [x] (* x x)))
    (f [x] (x > 10))))
```

## v2 Example: Safe computation chain

```air
; v1 — verbose chaining
(fn compute [(a :f64) (b :f64) (c :f64)] [:result :f64 :str]
  (chain-results
    (safe-div a b)
    (\ [(x :f64)] [:result :f64 :str]
      (chain-results
        (safe-div x c)
        (\ [(y :f64)] [:result :f64 :str]
          (safe-sqrt y))))))

; v2 — monadic chaining
(fn compute [a b c]
  (with-ok [x (safe-div a b)
             y (safe-div x c)]
    (safe-sqrt y)))
```

---

## Token Budget Estimate for v2

Based on benchmark analysis:

| Construct | v1 tokens | v2 tokens | Savings |
|-----------|-----------|-----------|---------|
| `(fn f [(x :i64)] :i64 body)` | 8 | 4 `(fn f [x] body)` | 50% |
| `(let x :type val)` | 5 | 4 `(let x val in ...)` | 20% |
| `(match e [p => r])` | 7 | 5 `(? e [p r])` | 28% |
| `(\ [(x :t)] :t body)` | 8 | 3 `(f [x] body)` | 62% |
| Type annotation per binding | 2 | 0 (opt-in) | 100% |

**Projected aggregate reduction**: ~35-40% token savings over v1, bringing v2 close to Python parity or slightly under.

---

## Remaining Open Questions for v3

1. **Should infix be first-class or sugar?** Infix operators that desugar to prefix preserves the "operator-first" generation property while reducing token cost. But it adds two parsing modes.

2. **How should multiline programs structure?** V2 still uses parens. An alternative is significant whitespace — but this was explicitly rejected in v1 for requiring the model to count spaces. This remains the right call.

3. **Are `:keywords` as types worth it?** `:i64`, `:str` etc. consume 2 tokens each (`:` + name). Could these be single tokens if the type system used 1-char shorthands: `N` for number, `S` for string, `B` for bool? Probably too cryptic to generate reliably.

4. **Module system needs rethinking**: V1's flat namespaces are good but the `(use module [syms])` form is verbose. A `@module/sym` reference syntax might be more LLM-friendly (single recognizable token form).

---

## Design Lesson: Metrics Matter

The v1 spec was designed from first principles reasoning about LLM cognition. The benchmark showed that **token count** and **structural overhead** (parens) were more important than the theoretical benefits of prefix notation.

Key revised hypothesis for AI-optimized languages:

> **The right language for AI generation minimizes structural overhead (brackets, punctuation) while maximizing local-context sufficiency (each token's meaning is clear from its immediate neighbors, not from long-range context).**

V1 maximized local-context sufficiency (prefix notation, explicit types) but minimized poorly (parenthesis overhead, verbose annotations). V2 attempts to rebalance toward both goals simultaneously.
