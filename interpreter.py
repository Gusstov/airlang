"""
AIR Language Interpreter v2
AI-Optimized Representation Language

New in v2:
  Syntax
    ?           short form for match  (arms without =>)
    f           short form for lambda (f [params] body)
    let...in    expression-style binding: (let x v in body)
                multi-binding:           (let [x v  y w] in body)
    infix sugar (a + b) desugars to (+ a b)  — one operator per paren pair
    ->          threading macro: (-> val f1 (f2 extra) f3)
    with-ok     monadic Result chaining
    when/unless convenience conditionals
  Match
    guard patterns: [pat when guard result]
    => is now optional in v2-style arms
  Types
    dict        first-class hash map: (dict :k1 v1 :k2 v2)
    positional shape construction: (Person "Alice" 30)
  Builtins
    char predicates: digit? alpha? alnum? whitespace? upper? lower?
                     char-code  code-char
    string extras:   str-upper str-lower str-trim str-trim-left str-trim-right
                     str-at str-slice str-index str-replace str-repeat
                     str-starts-with? str-ends-with?
                     parse-int parse-float
    list extras:     any all count find last init take drop reverse
                     unique concat index-of group-by
    dict ops:        dict-set dict-get dict-get-or dict-has? dict-remove
                     dict-update dict-merge dict-size dict-filter dict-map
                     dict-from-pairs dict-to-pairs
    result/option:   result-map result-map-err option-map option-or
                     none? result? option?
    type checks:     dict? fn? shape? shape-type
    math:            sqrt log log2 sin cos round  (proper math module)
    misc:            error assert identity apply compose
                     list-max list-min
  Errors
    line numbers in parse errors
    expression context in runtime errors
"""

from __future__ import annotations
import math
import re
import sys
from dataclasses import dataclass
from typing import Any, Optional


# ---------------------------------------------------------------------------
# AIRString — marks string literals as self-evaluating (not symbols)
# ---------------------------------------------------------------------------

class AIRString(str):
    """A parsed string literal — self-evaluating, never a symbol lookup."""
    pass


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r'(?:'
    r'"(?:[^"\\]|\\.)*"'                    # string literals
    r'|;[^\n]*'                             # line comments
    r'|[()\[\]]'                            # parens and brackets
    r'|:[a-zA-Z_][a-zA-Z0-9_\-]*'         # keywords  :foo
    r'|-?[0-9]+\.[0-9]+'                   # float
    r'|-?[0-9]+'                            # integer
    r'|[a-zA-Z_!][a-zA-Z0-9_\-!?]*'       # identifiers
    r'|>>='                                 # monad bind
    r'|->'                                  # threading operator
    r'|<='                                  # <=
    r'|>='                                  # >=
    r'|!='                                  # !=
    r'|[-+*/=<>]'                           # single-char operators
    r'|\S+'                                 # anything else
    r')'
)

# Operators that trigger infix sugar when in middle position: (a op b)
INFIX_OPS = frozenset({
    '+', '-', '*', '/', 'mod', 'pow',
    '=', '!=', '<', '>', '<=', '>=',
    'and', 'or', '>>=',
})

# Special form heads — not looked up as variables
LAMBDA_HEADS = frozenset({'\\', 'f'})


def tokenize_with_positions(src: str) -> list[tuple[str, int, int]]:
    """Return list of (token, line, col) tuples, stripping comments."""
    tokens: list[tuple[str, int, int]] = []
    line, col = 1, 1
    pos = 0
    while pos < len(src):
        ch = src[pos]
        if ch == '\n':
            line += 1
            col = 1
            pos += 1
            continue
        if ch in ' \t\r':
            col += 1
            pos += 1
            continue
        m = TOKEN_RE.match(src, pos)
        if m:
            tok = m.group()
            if not tok.startswith(';'):
                tokens.append((tok, line, col))
            newlines = tok.count('\n')
            if newlines:
                line += newlines
                col = len(tok) - tok.rfind('\n')
            else:
                col += len(tok)
            pos = m.end()
        else:
            col += 1
            pos += 1
    return tokens


def tokenize(src: str) -> list[str]:
    return [t for t, _, _ in tokenize_with_positions(src)]


# ---------------------------------------------------------------------------
# Parser — produces nested Python lists (S-expressions)
# ---------------------------------------------------------------------------

def parse(tokens: list[str], positions: Optional[list[tuple[int, int]]] = None) -> list[Any]:
    """Parse token list into a list of top-level S-expressions."""
    pos = [0]

    def src_pos() -> tuple[int, int]:
        if positions and pos[0] < len(positions):
            return positions[pos[0]]
        return (0, 0)

    def peek() -> Optional[str]:
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume() -> str:
        t = tokens[pos[0]]
        pos[0] += 1
        return t

    def parse_expr() -> Any:
        t = peek()
        if t is None:
            raise SyntaxError("Unexpected end of input")
        open_pos = src_pos()
        if t == '(':
            consume()
            items: list = []
            while peek() != ')':
                if peek() is None:
                    raise SyntaxError(
                        f"Unclosed '(' opened at line {open_pos[0]}, col {open_pos[1]}"
                    )
                items.append(parse_expr())
            consume()
            return items
        elif t == '[':
            consume()
            items = []
            while peek() != ']':
                if peek() is None:
                    raise SyntaxError(
                        f"Unclosed '[' opened at line {open_pos[0]}, col {open_pos[1]}"
                    )
                items.append(parse_expr())
            consume()
            return ['__list__'] + items
        elif t in (')', ']'):
            l, c = src_pos()
            raise SyntaxError(f"Unexpected '{t}' at line {l}, col {c}")
        else:
            consume()
            return parse_atom(t)

    def parse_atom(t: str) -> Any:
        if '.' in t and not t.startswith(':'):
            try:
                return float(t)
            except ValueError:
                pass
        try:
            return int(t)
        except ValueError:
            pass
        if t == 'true':
            return True
        if t == 'false':
            return False
        if t == 'nil':
            return None
        if t.startswith('"'):
            raw = t[1:-1]
            raw = (raw
                   .replace('\\"', '"')
                   .replace('\\n', '\n')
                   .replace('\\t', '\t')
                   .replace('\\r', '\r')
                   .replace('\\\\', '\\'))
            return AIRString(raw)
        return t

    exprs: list = []
    while peek() is not None:
        exprs.append(parse_expr())
    return exprs


def parse_src(src: str) -> list[Any]:
    """Full pipeline: tokenize with positions, then parse."""
    tok_pos_list = tokenize_with_positions(src)
    tokens = [t for t, _, _ in tok_pos_list]
    positions = [(l, c) for _, l, c in tok_pos_list]
    return parse(tokens, positions)


# ---------------------------------------------------------------------------
# Runtime value types
# ---------------------------------------------------------------------------

@dataclass
class AIRFunction:
    name: str
    params: list[tuple[str, str]]  # (param_name, type_annotation)
    ret_type: str
    body: Any
    closure: 'Environment'

    def __repr__(self) -> str:
        return f"<fn {self.name}>"


@dataclass
class AIRShape:
    """A shape instance (record/struct)."""
    type_name: str
    fields: dict[str, Any]

    def __repr__(self) -> str:
        pairs = ' '.join(f':{k} {_air_repr(v)}' for k, v in self.fields.items())
        return f'({self.type_name} {pairs})'


@dataclass
class AIRResult:
    is_ok: bool
    value: Any

    def __repr__(self) -> str:
        tag = 'ok' if self.is_ok else 'err'
        return f'(:{tag} {_air_repr(self.value)})'


@dataclass
class AIROption:
    has_value: bool
    value: Any = None

    def __repr__(self) -> str:
        if self.has_value:
            return f'(:some {_air_repr(self.value)})'
        return ':none'


@dataclass
class TailCall:
    """Sentinel used by the tail-call trampoline."""
    fn: AIRFunction
    args: dict[str, Any]


# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------

class Environment:
    def __init__(self, parent: Optional['Environment'] = None):
        self.bindings: dict[str, Any] = {}
        self.parent = parent

    def get(self, name: str) -> Any:
        if name in self.bindings:
            return self.bindings[name]
        if self.parent is not None:
            return self.parent.get(name)
        raise NameError(f"Undefined: {name!r}")

    def set(self, name: str, value: Any) -> None:
        self.bindings[name] = value

    def child(self) -> 'Environment':
        return Environment(parent=self)


# ---------------------------------------------------------------------------
# Shape registry
# ---------------------------------------------------------------------------

SHAPES: dict[str, list[str]] = {}


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

def _strip_kw(k: Any) -> Any:
    """Strip leading ':' from a keyword string."""
    if isinstance(k, str) and k.startswith(':'):
        return k[1:]
    return k


def _air_repr(v: Any) -> str:
    """AIR-style representation of a runtime value."""
    if v is None:
        return 'nil'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, str):
        escaped = v.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\t', '\\t')
        return f'"{escaped}"'
    if isinstance(v, list):
        return '[' + ' '.join(_air_repr(x) for x in v) + ']'
    if isinstance(v, dict):
        if not v:
            return '(dict)'
        pairs = ' '.join(f':{k} {_air_repr(val)}' for k, val in v.items())
        return f'(dict {pairs})'
    if isinstance(v, (AIRShape, AIRResult, AIROption, AIRFunction)):
        return repr(v)
    return repr(v)


def _air_to_str(v: Any) -> str:
    """Convert AIR value to display string (for print/println)."""
    if v is None:
        return 'nil'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, list):
        return '[' + ' '.join(_air_to_str(x) for x in v) + ']'
    if isinstance(v, dict):
        if not v:
            return '(dict)'
        pairs = ' '.join(f':{k} {_air_to_str(val)}' for k, val in v.items())
        return f'(dict {pairs})'
    return str(v)


def _air_error(msg: Any) -> None:
    raise RuntimeError(str(msg))


def _air_assert(cond: Any, *args: Any) -> None:
    if not cond:
        msg = str(args[0]) if args else 'assertion failed'
        raise RuntimeError(msg)


# ---------------------------------------------------------------------------
# Interpreter
# ---------------------------------------------------------------------------

class Interpreter:
    def __init__(self):
        self.global_env = Environment()
        self._install_builtins()

    # ------------------------------------------------------------------
    # Builtins
    # ------------------------------------------------------------------

    def _install_builtins(self) -> None:
        e = self.global_env

        # Arithmetic
        e.set('+',   lambda a, b: a + b)
        e.set('-',   lambda a, b: a - b)
        e.set('*',   lambda a, b: a * b)
        e.set('/',   lambda a, b: (a / b) if isinstance(a, float) or isinstance(b, float) else a // b)
        e.set('mod', lambda a, b: a % b)
        e.set('pow', lambda a, b: a ** b)
        e.set('abs', lambda a: abs(a))
        e.set('neg', lambda a: -a)

        # Comparison
        e.set('=',  lambda a, b: a == b)
        e.set('!=', lambda a, b: a != b)
        e.set('<',  lambda a, b: a < b)
        e.set('>',  lambda a, b: a > b)
        e.set('<=', lambda a, b: a <= b)
        e.set('>=', lambda a, b: a >= b)

        # Logic
        e.set('and', lambda a, b: a and b)
        e.set('or',  lambda a, b: a or b)
        e.set('not', lambda a: not a)

        # ---- List operations ----
        e.set('map',      self._builtin_map)
        e.set('filter',   self._builtin_filter)
        e.set('fold',     self._builtin_fold)
        e.set('append',   lambda a, b: a + b)
        e.set('cons',     lambda x, lst: [x] + lst)
        e.set('head',     lambda lst: lst[0] if lst else None)
        e.set('tail',     lambda lst: lst[1:])
        e.set('last',     lambda lst: lst[-1] if lst else None)
        e.set('init',     lambda lst: lst[:-1] if lst else [])
        e.set('nth',      lambda lst, i: lst[i])
        e.set('take',     lambda lst, n: lst[:n])
        e.set('drop',     lambda lst, n: lst[n:])
        e.set('reverse',  lambda lst: lst[::-1])
        e.set('len',      lambda lst: len(lst))
        e.set('empty?',   lambda lst: len(lst) == 0)
        e.set('concat',   lambda lists: [x for sub in lists for x in sub])
        e.set('flatten',  lambda lst: [x for sub in lst for x in (sub if isinstance(sub, list) else [sub])])
        e.set('range',    lambda a, b: list(range(a, b)))
        e.set('range-inc',lambda a, b: list(range(a, b + 1)))
        e.set('sort',     lambda lst: sorted(lst))
        e.set('sort-by',  lambda lst, fn: sorted(lst, key=lambda x: self._apply(fn, [x])))
        e.set('sum',      lambda lst: sum(lst))
        e.set('product',  lambda lst: math.prod(lst))
        e.set('zip',      lambda a, b: list(zip(a, b)))
        e.set('unzip',    lambda pairs: ([p[0] for p in pairs], [p[1] for p in pairs]))
        e.set('enumerate',lambda lst: list(enumerate(lst)))
        e.set('any',      lambda lst, fn: any(self._apply(fn, [x]) for x in lst))
        e.set('all',      lambda lst, fn: all(self._apply(fn, [x]) for x in lst))
        e.set('count',    lambda lst, fn: sum(1 for x in lst if self._apply(fn, [x])))
        e.set('find',     lambda lst, fn: next((x for x in lst if self._apply(fn, [x])), None))
        e.set('index-of', lambda lst, x: lst.index(x) if x in lst else -1)
        e.set('unique',   lambda lst: list(dict.fromkeys(lst)))
        e.set('group-by', self._builtin_group_by)
        e.set('list-max', lambda lst: max(lst))
        e.set('list-min', lambda lst: min(lst))
        e.set('max',      lambda a, b: max(a, b))
        e.set('min',      lambda a, b: min(a, b))

        # ---- String operations ----
        e.set('str-concat',      lambda a, b: str(a) + str(b))
        e.set('str-len',         lambda s: len(s))
        e.set('str-split',       lambda s, sep: list(s) if sep == '' else s.split(sep))
        e.set('str-join',        lambda lst, sep: sep.join(str(x) for x in lst))
        e.set('str-contains',    lambda s, sub: sub in s)
        e.set('str-starts-with?',lambda s, prefix: s.startswith(prefix))
        e.set('str-ends-with?',  lambda s, suffix: s.endswith(suffix))
        e.set('str-upper',       lambda s: s.upper())
        e.set('str-lower',       lambda s: s.lower())
        e.set('str-trim',        lambda s: s.strip())
        e.set('str-trim-left',   lambda s: s.lstrip())
        e.set('str-trim-right',  lambda s: s.rstrip())
        e.set('str-replace',     lambda s, old, new: s.replace(old, new))
        e.set('str-at',          lambda s, i: s[i])
        e.set('str-slice',       lambda s, a, b: s[a:b])
        e.set('str-index',       lambda s, sub: s.find(sub))
        e.set('str-repeat',      lambda s, n: s * n)
        e.set('str',             _air_to_str)
        e.set('int',             lambda x: int(x))
        e.set('float',           lambda x: float(x))
        e.set('parse-int',       self._parse_int)
        e.set('parse-float',     self._parse_float)
        e.set('char->int',       lambda c: ord(c) if len(c) == 1 else None)
        e.set('int->char',       lambda n: chr(n))

        # ---- Character predicates (single-char strings) ----
        e.set('digit?',      lambda c: len(c) == 1 and c.isdigit())
        e.set('alpha?',      lambda c: len(c) == 1 and c.isalpha())
        e.set('alnum?',      lambda c: len(c) == 1 and c.isalnum())
        e.set('whitespace?', lambda c: len(c) == 1 and c.isspace())
        e.set('upper?',      lambda c: len(c) == 1 and c.isupper())
        e.set('lower?',      lambda c: len(c) == 1 and c.islower())
        e.set('char-code',   lambda c: ord(c) if len(c) == 1 else None)
        e.set('code-char',   lambda n: chr(n))

        # ---- Option / Result ----
        e.set('some',           lambda x: AIROption(True, x))
        e.set('none',           AIROption(False))
        e.set('ok',             lambda x: AIRResult(True, x))
        e.set('err',            lambda x: AIRResult(False, x))
        e.set('unwrap',         self._unwrap)
        e.set('unwrap-or',      lambda r, default: r.value if self._is_present(r) else default)
        e.set('ok?',            lambda r: isinstance(r, AIRResult) and r.is_ok)
        e.set('err?',           lambda r: isinstance(r, AIRResult) and not r.is_ok)
        e.set('some?',          lambda r: isinstance(r, AIROption) and r.has_value)
        e.set('none?',          lambda r: isinstance(r, AIROption) and not r.has_value)
        e.set('result?',        lambda x: isinstance(x, AIRResult))
        e.set('option?',        lambda x: isinstance(x, AIROption))
        e.set('result-map',     lambda r, fn: AIRResult(True, self._apply(fn, [r.value])) if (isinstance(r, AIRResult) and r.is_ok) else r)
        e.set('result-map-err', lambda r, fn: r if (isinstance(r, AIRResult) and r.is_ok) else AIRResult(False, self._apply(fn, [r.value])))
        e.set('option-map',     lambda o, fn: AIROption(True, self._apply(fn, [o.value])) if (isinstance(o, AIROption) and o.has_value) else o)
        e.set('option-or',      lambda o, default: o.value if (isinstance(o, AIROption) and o.has_value) else default)

        # ---- I/O ----
        e.set('print',    lambda x: print(_air_to_str(x), end='') or None)
        e.set('println',  lambda x: print(_air_to_str(x)) or None)
        e.set('read-line',lambda: input())

        # ---- Accessors ----
        e.set('get',  self._builtin_get)
        e.set('keys', lambda d: list(d.fields.keys()) if isinstance(d, AIRShape) else list(d.keys()))
        e.set('vals', lambda d: list(d.fields.values()) if isinstance(d, AIRShape) else list(d.values()))

        # ---- Dict operations ----
        e.set('dict-set',       lambda d, k, v: {**d, _strip_kw(k): v})
        e.set('dict-get',       lambda d, k: d.get(_strip_kw(k)))
        e.set('dict-get-or',    lambda d, k, default: d.get(_strip_kw(k), default))
        e.set('dict-has?',      lambda d, k: _strip_kw(k) in d)
        e.set('dict-remove',    lambda d, k: {kk: vv for kk, vv in d.items() if kk != _strip_kw(k)})
        e.set('dict-update',    lambda d, k, fn: {**d, _strip_kw(k): self._apply(fn, [d.get(_strip_kw(k))])})
        e.set('dict-merge',     lambda a, b: {**a, **b})
        e.set('dict-size',      lambda d: len(d))
        e.set('dict-filter',    lambda d, fn: {k: v for k, v in d.items() if self._apply(fn, [k, v])})
        e.set('dict-map',       lambda d, fn: {k: self._apply(fn, [v]) for k, v in d.items()})
        e.set('dict-from-pairs',lambda pairs: {_strip_kw(p[0]): p[1] for p in pairs if isinstance(p, list) and len(p) >= 2})
        e.set('dict-to-pairs',  lambda d: [[k, v] for k, v in d.items()])

        # ---- Type predicates ----
        e.set('list?',   lambda x: isinstance(x, list))
        e.set('dict?',   lambda x: isinstance(x, dict))
        e.set('int?',    lambda x: isinstance(x, int) and not isinstance(x, bool))
        e.set('float?',  lambda x: isinstance(x, float))
        e.set('str?',    lambda x: isinstance(x, str))
        e.set('bool?',   lambda x: isinstance(x, bool))
        e.set('nil?',    lambda x: x is None)
        e.set('fn?',     lambda x: isinstance(x, AIRFunction) or callable(x))
        e.set('shape?',  lambda x: isinstance(x, AIRShape))
        e.set('shape-type', lambda x: x.type_name if isinstance(x, AIRShape) else None)

        # ---- Math ----
        e.set('floor', lambda x: math.floor(x))
        e.set('ceil',  lambda x: math.ceil(x))
        e.set('round', lambda x: round(x))
        e.set('sqrt',  lambda x: math.sqrt(x))
        e.set('log',   lambda x: math.log(x))
        e.set('log2',  lambda x: math.log2(x))
        e.set('sin',   lambda x: math.sin(x))
        e.set('cos',   lambda x: math.cos(x))
        e.set('tan',   lambda x: math.tan(x))
        e.set('pi',    math.pi)
        e.set('e',     math.e)

        # ---- Misc ----
        e.set('error',    _air_error)
        e.set('assert',   _air_assert)
        e.set('identity', lambda x: x)
        e.set('apply',    lambda fn, args: self._apply(fn, args))
        e.set('compose',  lambda f, g: _Composed(f, g, self))

    # ------------------------------------------------------------------
    # Builtin helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_present(r: Any) -> bool:
        if isinstance(r, AIRResult):
            return r.is_ok
        if isinstance(r, AIROption):
            return r.has_value
        return False

    @staticmethod
    def _unwrap(r: Any) -> Any:
        if isinstance(r, AIRResult) and r.is_ok:
            return r.value
        if isinstance(r, AIROption) and r.has_value:
            return r.value
        raise RuntimeError(f"unwrap failed: {r!r}")

    @staticmethod
    def _parse_int(s: str) -> AIRResult:
        try:
            return AIRResult(True, int(s))
        except (ValueError, TypeError):
            return AIRResult(False, f"not an integer: {s!r}")

    @staticmethod
    def _parse_float(s: str) -> AIRResult:
        try:
            return AIRResult(True, float(s))
        except (ValueError, TypeError):
            return AIRResult(False, f"not a float: {s!r}")

    def _builtin_get(self, collection: Any, key: Any) -> Any:
        if isinstance(collection, AIRShape):
            k = _strip_kw(key)
            if k not in collection.fields:
                raise KeyError(f"Shape {collection.type_name!r} has no field {key!r}")
            return collection.fields[k]
        if isinstance(collection, dict):
            k = _strip_kw(key)
            if k not in collection:
                raise KeyError(f"Key not found: {key!r}")
            return collection[k]
        if isinstance(collection, (list, tuple)):
            return collection[key]
        if isinstance(collection, str):
            return collection[key]
        raise TypeError(f"get: cannot index {type(collection).__name__}")

    def _builtin_map(self, lst: list, fn: Any) -> list:
        return [self._apply(fn, [x]) for x in lst]

    def _builtin_filter(self, lst: list, fn: Any) -> list:
        return [x for x in lst if self._apply(fn, [x])]

    def _builtin_fold(self, lst: list, init: Any, fn: Any) -> Any:
        acc = init
        for x in lst:
            acc = self._apply(fn, [acc, x])
        return acc

    def _builtin_group_by(self, lst: list, fn: Any) -> dict:
        result: dict = {}
        for x in lst:
            key = self._apply(fn, [x])
            if key not in result:
                result[key] = []
            result[key].append(x)
        return result

    def _apply(self, fn: Any, args: list) -> Any:
        if callable(fn) and not isinstance(fn, AIRFunction):
            return fn(*args)
        if isinstance(fn, AIRFunction):
            env = fn.closure.child()
            for (pname, _), val in zip(fn.params, args):
                env.set(pname, val)
            return self._eval(fn.body, env)
        raise TypeError(f"Not callable: {fn!r}")

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def eval_program(self, src: str) -> Any:
        exprs = parse_src(src)
        result = None
        for expr in exprs:
            result = self._eval(expr, self.global_env)
        return result

    # ------------------------------------------------------------------
    # Evaluator — tail-call trampoline
    # ------------------------------------------------------------------

    def _eval(self, expr: Any, env: Environment) -> Any:
        while True:
            result = self._eval_once(expr, env)
            if isinstance(result, TailCall):
                fn = result.fn
                new_env = fn.closure.child()
                for pname, _ in fn.params:
                    new_env.set(pname, result.args[pname])
                expr = fn.body
                env = new_env
            else:
                return result

    # ------------------------------------------------------------------
    # Match arm parser
    # ------------------------------------------------------------------

    def _parse_match_arm(self, arm: list) -> tuple[Any, Any, Any]:
        """Return (pattern, result_expr, guard_expr) for a single match arm.

        Handles three arm styles:
          v1 with arrow:  [pat => result]
          v2 no arrow:    [pat result]       — two consecutive items
          guard:          [pat when guard result]
        """
        arm_clean = [x for x in arm if x != '__list__']
        guard = None

        if '=>' in arm_clean:
            idx = arm_clean.index('=>')
            pat_items = arm_clean[:idx]
            result_exprs = arm_clean[idx + 1:]
        elif 'when' in arm_clean:
            idx = arm_clean.index('when')
            pat_items = arm_clean[:idx]
            guard = arm_clean[idx + 1]
            result_exprs = arm_clean[idx + 2:]
        else:
            # v2 style: first item is pattern, rest is result
            if len(arm_clean) < 2:
                raise SyntaxError(f"Match arm requires pattern and result: {arm}")
            pat_items = arm_clean[:1]
            result_exprs = arm_clean[1:]

        result_expr = result_exprs[0] if len(result_exprs) == 1 else ['seq'] + result_exprs

        if len(pat_items) == 1:
            pattern = pat_items[0]
        elif len(pat_items) == 0:
            pattern = None
        else:
            pattern = pat_items  # multi-element → list pattern

        return pattern, result_expr, guard

    # ------------------------------------------------------------------
    # Core evaluator
    # ------------------------------------------------------------------

    def _eval_once(self, expr: Any, env: Environment) -> Any:  # noqa: C901 (complexity)
        # --- Atoms ---
        if isinstance(expr, (int, float, bool, type(None))):
            return expr
        if isinstance(expr, AIRString):
            return str(expr)
        if isinstance(expr, str):
            if expr.startswith(':'):
                return expr          # keyword — self-evaluating
            return env.get(expr)    # variable lookup

        if not isinstance(expr, list):
            return expr

        if not expr:
            return None

        # Bracket list literal
        if expr[0] == '__list__':
            return [self._eval(e, env) for e in expr[1:]]

        head = expr[0]

        # ================================================================
        # Special forms
        # ================================================================

        if head in ('module', 'use', 'alias'):
            return None

        # ---- let ----
        if head == 'let':
            if 'in' in expr:
                # let...in expression form
                in_idx = expr.index('in')
                binding_part = expr[1:in_idx]
                body_exprs = expr[in_idx + 1:]
                body = body_exprs[0] if len(body_exprs) == 1 else ['seq'] + body_exprs
                let_env = env.child()

                if (len(binding_part) == 2
                        and isinstance(binding_part[0], str)
                        and not binding_part[0].startswith(':')):
                    # (let name val in body) — single binding
                    name, val_expr = binding_part
                    let_env.set(name, self._eval(val_expr, env))

                elif (len(binding_part) == 2
                        and isinstance(binding_part[0], list)):
                    # (let [n1 n2 ...] val in body) — list destructuring
                    names = [p for p in binding_part[0] if p != '__list__']
                    val = self._eval(binding_part[1], env)
                    if not isinstance(val, list):
                        raise TypeError(f"let destructuring: expected list, got {type(val).__name__}")
                    for n, v in zip(names, val):
                        let_env.set(n, v)

                elif len(binding_part) == 1 and isinstance(binding_part[0], list):
                    # (let [x v1  y v2  ...] in body) — bracket multi-binding
                    pairs = [p for p in binding_part[0] if p != '__list__']
                    i = 0
                    while i + 1 < len(pairs):
                        name = pairs[i]
                        val = self._eval(pairs[i + 1], let_env)
                        let_env.set(name, val)
                        i += 2

                elif len(binding_part) >= 4 and len(binding_part) % 2 == 0:
                    # (let n1 v1  n2 v2  ... in body) — flat multi-binding (sequential)
                    i = 0
                    while i + 1 < len(binding_part):
                        name = binding_part[i]
                        val = self._eval(binding_part[i + 1], let_env)
                        let_env.set(name, val)
                        i += 2

                else:
                    raise SyntaxError(f"Invalid let...in form: {expr}")
                return self._eval(body, let_env)

            # Statement-style let (v1 compat): (let name :type val) or (let name val)
            if len(expr) == 4:
                _, name, _type, val_expr = expr
            elif len(expr) == 3:
                _, name, val_expr = expr
            else:
                raise SyntaxError(f"Invalid let: {expr}")
            val = self._eval(val_expr, env)
            env.set(name, val)
            return val

        # ---- fn ----
        if head == 'fn':
            name = expr[1]
            params_raw = expr[2]
            if isinstance(params_raw, str) and params_raw.startswith(':'):
                # (fn name :ret-type body)
                params: list = []
                body_exprs = expr[3:] if len(expr) > 3 else [None]
            else:
                params = self._parse_params(params_raw)
                rest = expr[3:]
                if rest and isinstance(rest[0], str) and rest[0].startswith(':'):
                    rest = rest[1:]   # skip optional return type
                body_exprs = rest if rest else [None]
            body = body_exprs[0] if len(body_exprs) == 1 else ['seq'] + body_exprs
            fn = AIRFunction(name=name, params=params, ret_type='', body=body, closure=env)
            env.set(name, fn)
            return fn

        # ---- lambda: \ or f ----
        if head == '\\':
            return self._make_lambda(expr, env)

        if head == 'f' and len(expr) > 1 and isinstance(expr[1], list) and (not expr[1] or expr[1][0] == '__list__'):
            return self._make_lambda(expr, env)

        # ---- seq / do ----
        if head in ('seq', 'do'):
            result = None
            for sub in expr[1:]:
                result = self._eval(sub, env)
            return result

        # ---- match / ? ----
        if head in ('match', '?'):
            val = self._eval(expr[1], env)
            for arm in expr[2:]:
                if not isinstance(arm, list):
                    raise SyntaxError(f"Expected match arm (bracket list), got: {arm!r}")
                pattern, result_expr, guard = self._parse_match_arm(arm)
                match_env = env.child()
                if self._match_pattern(pattern, val, match_env):
                    if guard is not None and not self._eval(guard, match_env):
                        continue
                    return self._eval(result_expr, match_env)
            raise RuntimeError(f"Non-exhaustive match on {_air_repr(val)}")

        # ---- shape ----
        if head == 'shape':
            shape_name = expr[1]
            fields = [fd[0] for fd in expr[2:] if isinstance(fd, list) and fd]
            SHAPES[shape_name] = fields

            def _make_ctor(sname: str, sfields: list) -> Any:
                def ctor(*args: Any, **kwargs: Any) -> AIRShape:
                    if args:
                        return AIRShape(type_name=sname, fields=dict(zip(sfields, args)))
                    return AIRShape(type_name=sname, fields=dict(kwargs))
                return ctor

            env.set(shape_name, _make_ctor(shape_name, fields))
            return None

        # ---- dict literal ----
        if head == 'dict':
            # (dict :k1 v1 :k2 v2 ...) or (dict) for empty
            result_dict: dict = {}
            args_raw = expr[1:]
            i = 0
            while i + 1 <= len(args_raw) - 1:
                k = args_raw[i]
                v = self._eval(args_raw[i + 1], env)
                key = k[1:] if isinstance(k, str) and k.startswith(':') else self._eval(k, env)
                result_dict[key] = v
                i += 2
            return result_dict

        # ---- effect! ----
        if head == 'effect!':
            return self._eval(expr[-1], env)

        # ---- if ----
        if head == 'if':
            cond = self._eval(expr[1], env)
            return self._eval(expr[2] if cond else expr[3], env)

        # ---- cond ----
        if head == 'cond':
            for arm in expr[1:]:
                arm_clean = arm if not isinstance(arm, list) else [x for x in arm if x != '__list__']
                if arm_clean[0] in ('else', 'otherwise') or arm_clean[0] is True:
                    return self._eval(arm_clean[1], env)
                if self._eval(arm_clean[0], env):
                    return self._eval(arm_clean[1], env)
            return None

        # ---- when / unless ----
        if head == 'when':
            return self._eval(expr[2], env) if self._eval(expr[1], env) else None

        if head == 'unless':
            return self._eval(expr[2], env) if not self._eval(expr[1], env) else None

        # ---- quote ----
        if head == 'quote':
            return expr[1]

        # ---- -> threading macro ----
        if head == '->':
            # (-> val step1 step2 ...)
            # Each step: bare fn, (fn extra-args...) → val threaded as first arg,
            #            or lambda form → evaluated then applied to val
            val = self._eval(expr[1], env)
            for step in expr[2:]:
                if isinstance(step, list) and step[0] != '__list__':
                    step_head = step[0]
                    if isinstance(step_head, str) and step_head in LAMBDA_HEADS:
                        # Lambda step: evaluate the whole form, apply to val
                        fn = self._eval(step, env)
                        val = self._call_positional(fn, [val])
                    else:
                        # (fn-name extra-args...) — thread val as first positional arg
                        fn = self._eval(step_head, env)
                        extra = [self._eval(a, env) for a in step[1:]]
                        val = self._call_positional(fn, [val] + extra)
                else:
                    fn = self._eval(step, env)
                    val = self._call_positional(fn, [val])
            return val

        # ---- with-ok monadic chaining ----
        if head == 'with-ok':
            # (with-ok [x expr1  y expr2  ...] body)
            bindings = [p for p in expr[1] if p != '__list__']
            body = expr[2] if len(expr) > 2 else None
            ok_env = env.child()
            i = 0
            while i + 1 < len(bindings):
                bname = bindings[i]
                result_val = self._eval(bindings[i + 1], ok_env)
                if isinstance(result_val, AIRResult):
                    if result_val.is_ok:
                        ok_env.set(bname, result_val.value)
                    else:
                        return result_val   # short-circuit
                elif isinstance(result_val, AIROption):
                    if result_val.has_value:
                        ok_env.set(bname, result_val.value)
                    else:
                        return result_val   # short-circuit
                else:
                    ok_env.set(bname, result_val)
                i += 2
            return self._eval(body, ok_env) if body is not None else None

        # ================================================================
        # Infix sugar: (a op b) → (op a b)
        # Fires when middle token is a binary operator and head is not an operator.
        # ================================================================
        if (len(expr) == 3
                and isinstance(expr[1], str)
                and expr[1] in INFIX_OPS
                and not (isinstance(expr[0], str) and expr[0] in INFIX_OPS)):
            op_fn = self.global_env.get(expr[1])
            left  = self._eval(expr[0], env)
            right = self._eval(expr[2], env)
            return op_fn(left, right)

        # ================================================================
        # Function call
        # ================================================================
        fn_val = self._eval(head, env)
        args_raw = expr[1:]

        # Keyword call: :k1 v1 :k2 v2 ...
        if args_raw and isinstance(args_raw[0], str) and args_raw[0].startswith(':'):
            kwargs: dict = {}
            i = 0
            while i + 1 <= len(args_raw) - 1:
                k = args_raw[i]
                v = self._eval(args_raw[i + 1], env)
                kwargs[k[1:]] = v
                i += 2
            return self._call_with_kwargs(fn_val, kwargs, env)

        # Positional call
        args = [self._eval(a, env) for a in args_raw]
        return self._call_positional(fn_val, args)

    # ------------------------------------------------------------------
    # Lambda construction
    # ------------------------------------------------------------------

    def _make_lambda(self, expr: list, env: Environment) -> AIRFunction:
        r"""Build an AIRFunction from a \\ or f form."""
        params_raw = expr[1] if len(expr) > 1 else []
        params = self._parse_params(params_raw) if isinstance(params_raw, list) else []
        rest = expr[2:]
        if rest and isinstance(rest[0], str) and rest[0].startswith(':'):
            rest = rest[1:]   # skip optional return type annotation
        body_exprs = rest if rest else [None]
        body = body_exprs[0] if len(body_exprs) == 1 else ['seq'] + body_exprs
        return AIRFunction(name='<lambda>', params=params, ret_type='', body=body, closure=env)

    # ------------------------------------------------------------------
    # Parameter parsing
    # ------------------------------------------------------------------

    def _parse_params(self, params_raw: list) -> list[tuple[str, str]]:
        """Parse [(param :type) ...] or [param ...] into [(name, type), ...]."""
        result: list = []
        if not isinstance(params_raw, list):
            return result
        for p in params_raw:
            if p == '__list__':
                continue
            if isinstance(p, list):
                p_clean = [x for x in p if x != '__list__']
                if len(p_clean) >= 2:
                    result.append((p_clean[0], p_clean[1]))
                elif len(p_clean) == 1:
                    result.append((p_clean[0], ':any'))
            elif isinstance(p, str) and not p.startswith(':') and p != '__list__':
                result.append((p, ':any'))
        return result

    # ------------------------------------------------------------------
    # Call helpers
    # ------------------------------------------------------------------

    def _call_positional(self, fn_val: Any, args: list) -> Any:
        if callable(fn_val) and not isinstance(fn_val, AIRFunction):
            return fn_val(*args)
        if isinstance(fn_val, AIRFunction):
            if len(args) != len(fn_val.params):
                raise TypeError(
                    f"fn {fn_val.name!r}: expected {len(fn_val.params)} args, got {len(args)}"
                )
            env = fn_val.closure.child()
            for (pname, _), val in zip(fn_val.params, args):
                env.set(pname, val)
            return self._eval(fn_val.body, env)
        raise TypeError(f"Not callable: {fn_val!r}")

    def _call_with_kwargs(self, fn_val: Any, kwargs: dict, env: Environment) -> Any:
        if isinstance(fn_val, AIRFunction):
            call_env = fn_val.closure.child()
            for pname, _ in fn_val.params:
                if pname not in kwargs:
                    raise TypeError(f"Missing arg {pname!r} in call to {fn_val.name!r}")
                call_env.set(pname, kwargs[pname])
            return self._eval(fn_val.body, call_env)
        if callable(fn_val):
            return fn_val(**kwargs)
        raise TypeError(f"Not callable with kwargs: {fn_val!r}")

    # ------------------------------------------------------------------
    # Pattern matcher
    # ------------------------------------------------------------------

    def _match_pattern(self, pattern: Any, value: Any, env: Environment) -> bool:
        # Wildcard
        if pattern == '_':
            return True
        # String literal pattern
        if isinstance(pattern, AIRString):
            return str(pattern) == str(value)
        # Numeric / bool / nil literal
        if isinstance(pattern, (int, float, bool, type(None))):
            return pattern == value
        if isinstance(pattern, str):
            if pattern.startswith(':'):
                if pattern == ':none':
                    return isinstance(value, AIROption) and not value.has_value
                if pattern == ':true':
                    return value is True
                if pattern == ':false':
                    return value is False
                return pattern == value
            # Variable binding
            env.set(pattern, value)
            return True
        if isinstance(pattern, list):
            pat = [p for p in pattern if p != '__list__']
            # Empty list
            if not pat:
                return isinstance(value, list) and len(value) == 0
            # Shape destructure: (ShapeName :field pat ...)
            if isinstance(pat[0], str) and pat[0][0].isupper():
                if not isinstance(value, AIRShape) or value.type_name != pat[0]:
                    return False
                i = 1
                while i + 1 < len(pat):
                    fname = _strip_kw(pat[i])
                    fpat = pat[i + 1]
                    if fname not in value.fields:
                        return False
                    if not self._match_pattern(fpat, value.fields[fname], env):
                        return False
                    i += 2
                return True
            # Option / Result tags
            if isinstance(pat[0], str) and pat[0].startswith(':'):
                tag = pat[0]
                if tag == ':some':
                    if not (isinstance(value, AIROption) and value.has_value):
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':ok':
                    if not (isinstance(value, AIRResult) and value.is_ok):
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':err':
                    if not (isinstance(value, AIRResult) and not value.is_ok):
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':none':
                    return isinstance(value, AIROption) and not value.has_value
                return False
            # List structural pattern [p1 p2 ...]
            if not isinstance(value, list) or len(value) != len(pat):
                return False
            return all(self._match_pattern(p, v, env) for p, v in zip(pat, value))
        return False


# ---------------------------------------------------------------------------
# Composed function (for compose builtin)
# ---------------------------------------------------------------------------

class _Composed:
    """f ∘ g : applies g then f."""
    def __init__(self, f: Any, g: Any, interp: Interpreter):
        self._f = f
        self._g = g
        self._interp = interp

    def __call__(self, x: Any) -> Any:
        return self._interp._apply(self._f, [self._interp._apply(self._g, [x])])


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run_file(path: str) -> None:
    with open(path) as fh:
        src = fh.read()
    interp = Interpreter()
    try:
        result = interp.eval_program(src)
        if result is not None:
            print(_air_to_str(result))
    except SyntaxError as exc:
        print(f"Syntax error: {exc}", file=sys.stderr)
        sys.exit(1)
    except NameError as exc:
        print(f"Name error: {exc}", file=sys.stderr)
        sys.exit(1)
    except TypeError as exc:
        print(f"Type error: {exc}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as exc:
        print(f"Runtime error: {exc}", file=sys.stderr)
        sys.exit(1)


def repl() -> None:
    try:
        import readline  # noqa: F401
    except ImportError:
        pass
    interp = Interpreter()
    print("AIR v2 REPL — Ctrl-D or (quit) to exit")
    while True:
        try:
            line = input("air> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        line = line.strip()
        if line in ('(quit)', 'quit'):
            break
        if not line:
            continue
        try:
            result = interp.eval_program(line)
            if result is not None:
                print(f"=> {_air_repr(result)}")
        except Exception as exc:
            print(f"Error: {exc}")


if __name__ == '__main__':
    if len(sys.argv) > 1:
        run_file(sys.argv[1])
    else:
        repl()
