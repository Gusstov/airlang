# AIR Language — Post-Implementation Reflection

## The Surprising Result: AIR Uses MORE Tokens Than Python

The most important finding from the benchmark is uncomfortable: **AIR v1 uses 1.64x more tokens than Python** to express equivalent logic (AIR: 3182 tokens, Python: 1935 tokens, ratio 1.64x). The original hypothesis — that prefix notation and structural uniformity would reduce token count — was wrong.

### Why AIR v1 is token-heavy

**1. Mandatory type annotations at every binding site**

The spec mandated `(let name :type value)` everywhere. Benchmarks contain 40+ type annotations that contribute ~100 tokens of pure overhead. Python's type hints are optional and were excluded from the idiomatic Python versions.

Example overhead per binding:
- AIR: `(let words [:list :str] (str-split text " "))` = 9 tokens
- Python: `words = text.split(" ")` = 4 tokens

**2. Parenthesis cost exceeds operator-placement savings**

The AIR benchmarks have 908 parens (454 pairs) vs Python's 280 (140 pairs). Each extra paren pair is 2 tokens. Uniform prefix notation adds parens everywhere — even for `(+ a b)` vs `a + b`, the paren wrapper costs 2 tokens for every expression.

**3. Nested prefix notation compresses poorly**

Deeply nested prefix expressions like:
```air
(not (str-contains (str-join (map visited ...) ",") (str node)))
```
are hard to scan even for an LLM. Each level of nesting adds 2 parens. The infix equivalent reads left-to-right at a similar token cost without the nesting.

**4. List patterns require verbose multi-element syntax**

Pattern matching on `[(empty? pairs) found]` — a common pattern in the benchmarks — generates clunky output because the list pattern syntax `[true _]` requires parser-level disambiguation.

---

## What Actually Worked Well

**1. Uniform `get` accessor** — `(get thing key)` for both records and lists proved clean. No dot-notation ambiguity.

**2. Explicit `effect!` blocks** — Marking side-effectful code with `(effect! :io ...)` makes the boundary between pure and impure code visually scannable.

**3. Pattern matching as primary control** — Match arms were natural to generate. The flat structure (no nested if/else) is genuinely easier to complete. No "dangling else" problem.

**4. Keywords for shape fields** — `:field` vs `field` as a positional argument reduced transposition errors. When generating shape constructors, keyword arguments are self-documenting.

**5. Result/Option types** — The `(:ok v)` and `(:err e)` patterns in match arms are compact and unambiguous. Chaining with a `chain-results` combinator felt natural to generate.

---

## Design Errors and Misjudgments

**Error 1: Single-expression body was impractical without `let...in`**

The spec said "single expression body." In practice, every non-trivial function needs local bindings. I had to add implicit `seq` wrapping for multi-expression bodies and match arms. This is a spec violation in the name of pragmatics. The correct fix is a `let...in` form that makes binding part of the expression, not a statement.

**Error 2: Type annotations are the wrong tradeoff**

Mandatory annotations help reasoning but cost too many tokens. Optional annotations at call sites (not binding sites) would be better — annotate where you're uncertain, not everywhere.

**Error 3: Prefix notation has diminishing returns past 2 levels**

For `(+ a b)`, prefix is fine. For `(not (str-contains (str-join ...) ...))`, each level adds 2 parens. Infix for binary operators would save significant tokens without losing the structural benefits of prefix for multi-arg forms.

**Error 4: String literals needed a `AIRString` wrapper in the implementation**

The parser produces values, and the evaluator must distinguish "this is a string value" from "this is a symbol name." Python strings are both. The `AIRString` subclass was a kludge — the correct fix is to use a tagged representation from the start (a proper ADT for AST nodes).

---

## Ambiguity Analysis

**Cases where the spec v1 allows multiple valid interpretations:**

1. **`let` semantics**: Is `let` a statement (mutates env) or an expression (returns value in scope)? V1 is statement-style but the spec says "single-expression body" — contradiction.

2. **Match arm multi-expression**: `[pattern => e1 e2 e3]` — are e2 and e3 part of the arm or the next arm? The spec doesn't address this. I resolved it as implicit `seq` but it's ambiguous.

3. **`fn` with keyword vs positional args**: `(fn name [params] body)` at call site — do you call it positionally or with keywords? The spec says ">2 args use keywords" but function definitions don't enforce this.

4. **Integer division vs float division**: `(/ 5 2)` — is this `2` or `2.5`? The spec says no implicit coercion, so this should be `2`, but the rule isn't explicit.

5. **Keyword patterns in match**: `:some`, `:ok`, `:err` — are these literal keyword matches or destructuring tags? The spec lists them as patterns but the syntax is identical to keyword literals.

---

## Token Efficiency Revision

The benchmark reveals the key metric is **tokens per semantic unit** (per operation, per binding, per branch). AIR v1 scores:
- Per binding: ~9 tokens (AIR) vs ~4 tokens (Python)
- Per function definition: ~15 tokens (AIR) vs ~8 tokens (Python)
- Per match arm: ~8 tokens (AIR) vs ~4 tokens (Python for if/elif)

**Target for v2**: Reduce per-operation token cost by 30-40% while preserving structural clarity.

---

## Revised Language Priorities for v2

1. Drop mandatory type annotations — make them opt-in
2. Add `let...in` expression form replacing statement `let`
3. Allow infix binary operators as sugar: `a + b` desugars to `(+ a b)`
4. Shorten common patterns: `fn` → `f`, `match` → `?`, `:ok` → `ok`
5. Implicit result wrapping — functions that return without explicit `ok`/`err` auto-wrap
