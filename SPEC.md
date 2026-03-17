# AIR Language Specification v1.0
## AI-Optimized Representation Language

### Design Philosophy

AIR (AI-Optimized Representation) is designed for LLMs generating and reasoning about code, not for human readability. Every decision is grounded in how transformer-based models process tokens.

---

## Core Design Decisions

### 1. Fixed-arity, prefix notation for all expressions

**Decision:** All operations are `(op arg1 arg2 ...)` — uniform prefix, no infix, no postfix.

**Rationale:** LLMs predict tokens left-to-right. In infix `a + b * c`, the model must defer knowing the operator until mid-expression, creating ambiguity in the generation window. With prefix `(+ a (* b c))`, the operator is always the first token after `(`, so the model knows immediately what computation is being described. This mirrors how transformers build attention: early tokens dominate the context. Operator-first also eliminates precedence rules entirely — one fewer source of generation error.

**Evidence:** Studies on LLM code generation show higher accuracy on Lisp-like prefix than infix for nested arithmetic. Operator-first reduces the "dangling operator" error class.

### 2. Mandatory type annotations at all binding sites

**Decision:** Every binding explicitly states its type. No inference at call sites.

**Rationale:** When an LLM generates a function body, it must track types mentally across tokens. Explicit types at the binding site allow the model to "load" the type once and use it locally without maintaining long-range dependencies. Inference forces the model to reason backward — against the direction of generation.

**Design:** `(let name :type value)` and `(fn name [(param :type) ...] :ret-type body)`

### 3. Single-expression body with explicit sequencing

**Decision:** Function bodies are single expressions. Side-effects use `(seq e1 e2 ... result)`.

**Rationale:** A function that "does multiple things" is a cognitive bottleneck for generation. Single-expression bodies enforce that the model knows exactly what to generate: one expression. When sequencing is needed, `seq` makes it explicit. This eliminates the ambiguity of "did I finish the function body?".

### 4. Named argument blocks instead of positional arguments

**Decision:** All calls with >2 args use keyword syntax: `(fn-name :arg1 val1 :arg2 val2)`.

**Rationale:** Positional arguments require the model to count and track argument positions — a known LLM weakness. Keyword arguments are self-documenting and position-independent, reducing transposition errors. For 1-2 args, positional is still allowed as a special case for common patterns.

### 5. Pattern matching as primary control flow

**Decision:** No if/else. Control flow is `(match expr [pattern => expr] ...)`.

**Rationale:** `if/else` chains require the model to maintain alternating branches and track which one is "open." Pattern matching is a flat, exhaustive structure: the model generates one pattern-result pair at a time. Exhaustiveness checking catches missing cases. Each arm is self-contained — no open brace to close later.

### 6. Structural typing with explicit shape declarations

**Decision:** Types are declared shapes: `(shape Point [x :f64] [y :f64])`. Functions accept anything matching the shape.

**Rationale:** Nominal typing forces the model to look up type names. Structural typing lets the model generate locally — if a value has the right fields, it works. Shapes also serve as documentation inline with the code.

### 7. Modules as flat namespaced dictionaries

**Decision:** `(module name [...exports])` creates a flat namespace. Import: `(use module-name [sym1 sym2])`.

**Rationale:** Deep module hierarchies create long names that consume tokens and require the model to traverse a mental tree. Flat namespaces with explicit imports keep names short and visible at import time. The model sees exactly what is available.

### 8. No mutable state; explicit effect tracking

**Decision:** All values immutable. Effects (I/O, mutation) wrapped in `(effect! type body)`.

**Rationale:** Mutable state requires the model to track aliasing across tokens — a known source of LLM errors. Immutability means a name always refers to the same value. The `!` convention on effect blocks makes side-effect locations scannable without re-parsing.

### 9. Integer-indexed tuple access, not field names for anonymous data

**Decision:** `(get tuple 0)` for positional, `(get record :field)` for named.

**Rationale:** Uniform `get` syntax means the model applies one pattern for all data access. Field access via `.` notation is syntactic sugar that creates a separate prediction pattern the model must learn. Uniform access = lower error rate on field-access generation.

### 10. Whitespace-insensitive within expressions

**Decision:** Indentation is irrelevant. Structure is determined solely by parentheses.

**Rationale:** Indentation-sensitive languages force the model to count spaces while generating, creating a separate "indentation tracking" task alongside semantic tracking. Paren-delimited structure is unambiguous regardless of whitespace.

---

## Formal Syntax

```
program     ::= (module name [sym ...]) expr*
expr        ::= atom | list | string | number
atom        ::= [a-zA-Z_][a-zA-Z0-9_-]* | keyword
keyword     ::= :[a-zA-Z_][a-zA-Z0-9_-]*
number      ::= integer | float
integer     ::= -?[0-9]+
float       ::= -?[0-9]+\.[0-9]+
string      ::= "..." (standard escape sequences)
list        ::= ( expr* )

special     ::= let | fn | match | seq | shape | use | effect! | if
```

### Core Forms

```
;; Binding
(let name :type value)

;; Function definition
(fn name [(param :type) ...] :ret-type body-expr)

;; Anonymous function (lambda)
(\ [(param :type) ...] :ret-type body-expr)

;; Function call - positional (≤2 args)
(func arg1 arg2)

;; Function call - keyword (>2 args)
(func :param1 val1 :param2 val2 :param3 val3)

;; Pattern matching
(match expr
  [pattern => result-expr]
  [pattern => result-expr]
  [_ => default-expr])

;; Sequencing with effects
(seq
  expr1
  expr2
  result-expr)

;; Shape declaration
(shape Name
  [field1 :type1]
  [field2 :type2])

;; Construct a shape
(Name :field1 val1 :field2 val2)

;; Module declaration
(module name [export1 export2 ...])

;; Import
(use module-name [sym1 sym2])

;; Effect block
(effect! :io
  (seq
    (print "hello")
    (read-line)))

;; List literal
[elem1 elem2 elem3]

;; Get from tuple/record
(get collection key)

;; Map over list
(map list fn)

;; Filter
(filter list pred)

;; Fold
(fold list init fn)
```

---

## Type System

### Primitive Types
- `:i64` — 64-bit integer
- `:f64` — 64-bit float
- `:bool` — boolean
- `:str` — immutable string
- `:nil` — unit type

### Composite Types
- `[:list :type]` — homogeneous list
- `[:tuple :t1 :t2 ...]` — heterogeneous fixed-length
- `[:fn [:t1 :t2] :ret]` — function type
- `[:opt :type]` — optional (Some/None)
- `[:result :ok :err]` — result type

### Shape Types
Declared with `shape`, referenced by name.

### Type Aliases
`(alias NewName :existing-type)`

---

## Pattern Matching Patterns

```
42          ; literal match
:keyword    ; keyword match
_           ; wildcard
name        ; binding (captures value)
[p1 p2]     ; list destructure
(Name :f p) ; shape destructure
(:some p)   ; option unwrap
(:ok p)     ; result ok
(:err p)    ; result error
```

---

## Standard Library (Core)

### Arithmetic
`+ - * / mod pow abs neg`

### Comparison
`= != < > <= >=`

### Logic
`and or not`

### List Operations
`map filter fold append head tail len empty? cons`

### String Operations
`str-concat str-len str-split str-join str-contains`

### Option/Result
`some none ok err unwrap unwrap-or`

### I/O (effect! :io only)
`print println read-line read-file write-file`

---

## Semantics

- **Evaluation:** strict (eager), left-to-right
- **Scoping:** lexical, immutable bindings
- **Tail calls:** optimized (tail position in match arms and seq final expr)
- **Errors:** all errors are `:result` values; no exceptions
- **Numbers:** no implicit coercion between `:i64` and `:f64`

---

## Example Programs

### Fibonacci
```air
(fn fib [(n :i64)] :i64
  (match n
    [0 => 0]
    [1 => 1]
    [_ => (+ (fib (- n 1)) (fib (- n 2)))]))
```

### Map-filter pipeline
```air
(fn process [(nums [:list :i64])] [:list :i64]
  (filter
    (map nums (\ [(x :i64)] :i64 (* x x)))
    (\ [(x :i64)] :bool (> x 10))))
```

### Shape usage
```air
(shape Person
  [name :str]
  [age :i64])

(fn greet [(p :Person)] :str
  (str-concat "Hello " (get p :name)))
```

### Result handling
```air
(fn safe-div [(a :f64) (b :f64)] [:result :f64 :str]
  (match (= b 0.0)
    [true => (err "division by zero")]
    [false => (ok (/ a b))]))
```
