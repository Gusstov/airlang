"""
AIR Language Interpreter
AI-Optimized Representation Language

A tree-walking interpreter for the AIR language specification.
"""

from __future__ import annotations
import re
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


class AIRString(str):
    """A string VALUE (already parsed literal) — self-evaluating, never a symbol."""
    pass


# ---------------------------------------------------------------------------
# Tokenizer
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r'(?:'
    r'"(?:[^"\\]|\\.)*"'     # string literals
    r'|;[^\n]*'              # line comments
    r'|[()\[\]]'             # parens and brackets
    r'|:[a-zA-Z_][a-zA-Z0-9_\-]*'  # keywords  :foo
    r'|-?[0-9]+\.[0-9]+'    # float
    r'|-?[0-9]+'             # integer
    r'|[a-zA-Z_!][a-zA-Z0-9_\-!?]*'  # identifiers
    r'|\S+'                  # anything else (errors)
    r')'
)


def tokenize(src: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(src) if not t.startswith(';')]


# ---------------------------------------------------------------------------
# Parser — produces nested Python lists (S-expressions)
# ---------------------------------------------------------------------------

def parse(tokens: list[str]) -> list[Any]:
    """Parse a full program into a list of top-level expressions."""
    pos = [0]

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
        if t == '(':
            consume()
            items = []
            while peek() != ')':
                if peek() is None:
                    raise SyntaxError("Unclosed '('")
                items.append(parse_expr())
            consume()  # ')'
            return items
        elif t == '[':
            consume()
            items = []
            while peek() != ']':
                if peek() is None:
                    raise SyntaxError("Unclosed '['")
                items.append(parse_expr())
            consume()  # ']'
            return ['__list__'] + items
        elif t == ')' or t == ']':
            raise SyntaxError(f"Unexpected '{t}'")
        else:
            consume()
            return parse_atom(t)

    def parse_atom(t: str) -> Any:
        # Float
        if '.' in t and not t.startswith(':'):
            try:
                return float(t)
            except ValueError:
                pass
        # Integer
        try:
            return int(t)
        except ValueError:
            pass
        # Bool
        if t == 'true':
            return True
        if t == 'false':
            return False
        if t == 'nil':
            return None
        # String literal — wrap in AIRString to mark as self-evaluating value
        if t.startswith('"'):
            return AIRString(t[1:-1].replace('\\"', '"').replace('\\n', '\n').replace('\\t', '\t'))
        # Keyword or symbol
        return t

    exprs = []
    while peek() is not None:
        exprs.append(parse_expr())
    return exprs


# ---------------------------------------------------------------------------
# Runtime values
# ---------------------------------------------------------------------------

@dataclass
class AIRFunction:
    name: str
    params: list[tuple[str, str]]   # (name, type-annotation)
    ret_type: str
    body: Any
    closure: 'Environment'

    def __repr__(self):
        return f"<fn {self.name}>"


@dataclass
class AIRShape:
    """A shape instance (record)."""
    type_name: str
    fields: dict[str, Any]

    def __repr__(self):
        pairs = " ".join(f":{k} {v!r}" for k, v in self.fields.items())
        return f"({self.type_name} {pairs})"


@dataclass
class AIRResult:
    is_ok: bool
    value: Any

    def __repr__(self):
        tag = "ok" if self.is_ok else "err"
        return f"(:{tag} {self.value!r})"


@dataclass
class AIROption:
    has_value: bool
    value: Any = None

    def __repr__(self):
        if self.has_value:
            return f"(:some {self.value!r})"
        return ":none"


# Sentinel for tail calls
@dataclass
class TailCall:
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
        if self.parent:
            return self.parent.get(name)
        raise NameError(f"Undefined: {name!r}")

    def set(self, name: str, value: Any) -> None:
        self.bindings[name] = value

    def child(self) -> 'Environment':
        return Environment(parent=self)


# ---------------------------------------------------------------------------
# Shape registry
# ---------------------------------------------------------------------------

SHAPES: dict[str, list[str]] = {}   # name -> [field, ...]


# ---------------------------------------------------------------------------
# Evaluator
# ---------------------------------------------------------------------------

class Interpreter:
    def __init__(self):
        self.global_env = Environment()
        self._install_builtins()

    def _install_builtins(self):
        e = self.global_env
        # Arithmetic
        e.set('+',  lambda a, b: a + b)
        e.set('-',  lambda a, b: a - b)
        e.set('*',  lambda a, b: a * b)
        e.set('/',  lambda a, b: a / b if isinstance(a, float) else a // b)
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
        # List
        e.set('map',    self._builtin_map)
        e.set('filter', self._builtin_filter)
        e.set('fold',   self._builtin_fold)
        e.set('append', lambda a, b: a + b)
        e.set('head',   lambda lst: lst[0] if lst else None)
        e.set('tail',   lambda lst: lst[1:])
        e.set('len',    lambda lst: len(lst))
        e.set('empty?', lambda lst: len(lst) == 0)
        e.set('cons',   lambda x, lst: [x] + lst)
        e.set('nth',    lambda lst, i: lst[i])
        # String
        e.set('str-concat',   lambda a, b: str(a) + str(b))
        e.set('str-len',      lambda s: len(s))
        e.set('str-split',    lambda s, sep: list(s) if sep == '' else s.split(sep))
        e.set('str-join',     lambda lst, sep: sep.join(str(x) for x in lst))
        e.set('str-contains', lambda s, sub: sub in s)
        e.set('str',          lambda x: str(x))
        e.set('int',          lambda x: int(x))
        e.set('float',        lambda x: float(x))
        # Option/Result
        e.set('some',     lambda x: AIROption(True, x))
        e.set('none',     AIROption(False))
        e.set('ok',       lambda x: AIRResult(True, x))
        e.set('err',      lambda x: AIRResult(False, x))
        def _unwrap(r):
            if isinstance(r, AIRResult) and r.is_ok: return r.value
            if isinstance(r, AIROption) and r.has_value: return r.value
            raise RuntimeError(f"unwrap failed: {r!r}")
        e.set('unwrap', _unwrap)
        e.set('unwrap-or', lambda r, default: r.value if (isinstance(r, (AIRResult, AIROption)) and (r.is_ok if isinstance(r, AIRResult) else r.has_value)) else default)
        e.set('ok?',  lambda r: isinstance(r, AIRResult) and r.is_ok)
        e.set('err?', lambda r: isinstance(r, AIRResult) and not r.is_ok)
        e.set('some?', lambda r: isinstance(r, AIROption) and r.has_value)
        # I/O
        e.set('print',     lambda x: print(x, end=''))
        e.set('println',   lambda x: print(x))
        e.set('read-line', lambda: input())
        # Get accessor
        e.set('get', self._builtin_get)
        # Type checks
        e.set('list?',  lambda x: isinstance(x, list))
        e.set('int?',   lambda x: isinstance(x, int) and not isinstance(x, bool))
        e.set('float?', lambda x: isinstance(x, float))
        e.set('str?',   lambda x: isinstance(x, str))
        e.set('bool?',  lambda x: isinstance(x, bool))
        e.set('nil?',   lambda x: x is None)
        # Range
        e.set('range', lambda a, b: list(range(a, b)))
        e.set('range-inc', lambda a, b: list(range(a, b+1)))
        # Dict/record helpers
        e.set('keys', lambda d: list(d.fields.keys()) if isinstance(d, AIRShape) else list(d.keys()))
        e.set('vals', lambda d: list(d.fields.values()) if isinstance(d, AIRShape) else list(d.values()))
        # Math
        e.set('max', lambda a, b: max(a, b))
        e.set('min', lambda a, b: min(a, b))
        e.set('floor', lambda x: int(x))
        e.set('ceil',  lambda x: int(x) + (1 if x != int(x) else 0))
        e.set('sort',  lambda lst: sorted(lst))
        e.set('sort-by', lambda lst, key_fn: sorted(lst, key=lambda x: self._call_fn(key_fn, {'__arg0': x}, [x])))
        e.set('sum',   lambda lst: sum(lst))
        e.set('zip',   lambda a, b: list(zip(a, b)))
        e.set('enumerate', lambda lst: list(enumerate(lst)))
        e.set('flatten', lambda lst: [x for sub in lst for x in (sub if isinstance(sub, list) else [sub])])

    def _builtin_get(self, collection, key):
        if isinstance(collection, AIRShape):
            k = key[1:] if isinstance(key, str) and key.startswith(':') else key
            return collection.fields[k]
        if isinstance(collection, dict):
            k = key[1:] if isinstance(key, str) and key.startswith(':') else key
            return collection[k]
        if isinstance(collection, (list, tuple)):
            return collection[key]
        raise TypeError(f"get: cannot index {type(collection).__name__}")

    def _builtin_map(self, lst, fn):
        return [self._apply(fn, [x]) for x in lst]

    def _builtin_filter(self, lst, fn):
        return [x for x in lst if self._apply(fn, [x])]

    def _builtin_fold(self, lst, init, fn):
        acc = init
        for x in lst:
            acc = self._apply(fn, [acc, x])
        return acc

    def _apply(self, fn, args: list) -> Any:
        if callable(fn) and not isinstance(fn, AIRFunction):
            return fn(*args)
        if isinstance(fn, AIRFunction):
            env = fn.closure.child()
            for (pname, _), val in zip(fn.params, args):
                env.set(pname, val)
            return self._eval(fn.body, env)
        raise TypeError(f"Not callable: {fn!r}")

    def _call_fn(self, fn, kwargs: dict, args: list) -> Any:
        return self._apply(fn, args)

    def eval_program(self, src: str) -> Any:
        tokens = tokenize(src)
        exprs = parse(tokens)
        result = None
        for expr in exprs:
            result = self._eval(expr, self.global_env)
        return result

    def _eval(self, expr: Any, env: Environment) -> Any:
        # Tail-call trampoline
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

    def _eval_once(self, expr: Any, env: Environment) -> Any:
        # Atoms
        if isinstance(expr, (int, float, bool, type(None))):
            return expr
        if isinstance(expr, AIRString):
            return str(expr)   # already-evaluated string literal — self-evaluating
        if isinstance(expr, str):
            if expr.startswith(':'):
                return expr   # keyword is self-evaluating
            return env.get(expr)

        if not isinstance(expr, list):
            return expr

        if len(expr) == 0:
            return None

        # List literal from parser
        if expr[0] == '__list__':
            return [self._eval(e, env) for e in expr[1:]]

        head = expr[0]

        # Special forms
        if head == 'module':
            # (module name [exports...]) — just register exports
            return None

        if head == 'use':
            # (use module-name [sym1 sym2]) — no-op in single-file interpreter
            return None

        if head == 'alias':
            # (alias NewName :type) — type alias, no-op for runtime
            return None

        if head == 'let':
            # (let name :type value)  OR  (let name value)
            if len(expr) == 4:
                _, name, _type, val_expr = expr
            elif len(expr) == 3:
                _, name, val_expr = expr
            else:
                raise SyntaxError(f"Invalid let: {expr}")
            val = self._eval(val_expr, env)
            env.set(name, val)
            return val

        if head == 'fn':
            # (fn name [(param :type) ...] :ret-type body+)
            name = expr[1]
            params_raw = expr[2]
            if isinstance(params_raw, str) and params_raw.startswith(':'):
                # No params: (fn name :ret-type body+)
                params = []
                body_exprs = expr[3:] if len(expr) > 3 else [None]
            else:
                params = self._parse_params(params_raw)
                # Skip optional return type annotation
                rest = expr[3:]
                if rest and isinstance(rest[0], str) and rest[0].startswith(':'):
                    rest = rest[1:]
                body_exprs = rest if rest else [None]
            # Wrap multiple body exprs in implicit seq
            body = body_exprs[0] if len(body_exprs) == 1 else ['seq'] + body_exprs
            fn = AIRFunction(name=name, params=params, ret_type='', body=body, closure=env)
            env.set(name, fn)
            return fn

        if head == '\\':
            # (\ [(param :type) ...] :ret-type body+)
            params_raw = expr[1]
            params = self._parse_params(params_raw) if isinstance(params_raw, list) else []
            rest = expr[2:]
            if rest and isinstance(rest[0], str) and rest[0].startswith(':'):
                rest = rest[1:]
            body_exprs = rest if rest else [None]
            body = body_exprs[0] if len(body_exprs) == 1 else ['seq'] + body_exprs
            return AIRFunction(name='<lambda>', params=params, ret_type='', body=body, closure=env)

        if head == 'seq':
            # (seq e1 e2 ... result)
            result = None
            for sub in expr[1:]:
                result = self._eval(sub, env)
            return result

        if head == 'match':
            # (match expr [pattern => result] ...)
            val = self._eval(expr[1], env)
            for arm in expr[2:]:
                if not isinstance(arm, list) or '=>' not in arm:
                    raise SyntaxError(f"Invalid match arm: {arm}")
                # Strip __list__ sentinel from arm
                arm_clean = [x for x in arm if x != '__list__']
                arrow_idx = arm_clean.index('=>')
                pat_items = arm_clean[:arrow_idx]
                result_exprs = arm_clean[arrow_idx + 1:]
                # Wrap multiple result exprs in implicit seq
                result_expr = result_exprs[0] if len(result_exprs) == 1 else ['seq'] + result_exprs
                # If single pattern item, unwrap; if multiple, it's a list pattern
                if len(pat_items) == 1:
                    pattern = pat_items[0]
                elif len(pat_items) == 0:
                    pattern = None
                else:
                    pattern = pat_items  # multi-element = list pattern
                match_env = env.child()
                if self._match_pattern(pattern, val, match_env):
                    return self._eval(result_expr, match_env)
            raise RuntimeError(f"Non-exhaustive match on {val!r}")

        if head == 'shape':
            # (shape Name [field :type] ...)
            name = expr[1]
            fields = []
            for field_decl in expr[2:]:
                if isinstance(field_decl, list):
                    fields.append(field_decl[0])
            SHAPES[name] = fields
            # Register a constructor
            def make_constructor(shape_name, shape_fields):
                def constructor(**kwargs):
                    return AIRShape(type_name=shape_name, fields=kwargs)
                return constructor
            env.set(name, make_constructor(name, fields))
            return None

        if head == 'effect!':
            # (effect! :type body)
            # Just evaluate the body — effects are tracked semantically but not enforced
            return self._eval(expr[-1], env)

        if head == 'if':
            # (if cond then else)  — sugar for match, kept for convenience
            cond = self._eval(expr[1], env)
            return self._eval(expr[2] if cond else expr[3], env)

        if head == 'cond':
            # (cond [pred expr] ... [else expr])
            for arm in expr[1:]:
                if arm[0] == 'else' or arm[0] is True:
                    return self._eval(arm[1], env)
                if self._eval(arm[0], env):
                    return self._eval(arm[1], env)
            return None

        if head == 'do':
            # Alias for seq
            result = None
            for sub in expr[1:]:
                result = self._eval(sub, env)
            return result

        if head == 'quote':
            return expr[1]

        # Function call
        fn_val = self._eval(head, env)

        # Detect keyword-argument call
        args_raw = expr[1:]
        if args_raw and isinstance(args_raw[0], str) and args_raw[0].startswith(':'):
            # keyword call: :k1 v1 :k2 v2 ...
            kwargs = {}
            i = 0
            while i < len(args_raw):
                k = args_raw[i]
                v = self._eval(args_raw[i+1], env)
                kwargs[k[1:]] = v   # strip leading ':'
                i += 2
            return self._call_with_kwargs(fn_val, kwargs, env)
        else:
            # positional call
            args = [self._eval(a, env) for a in args_raw]
            return self._call_positional(fn_val, args)

    def _parse_params(self, params_raw: list) -> list[tuple[str, str]]:
        """Parse [(param :type) ...] or [param ...] into [(name, type), ...]"""
        result = []
        if not isinstance(params_raw, list):
            return result
        for p in params_raw:
            if p == '__list__':
                continue
            if isinstance(p, list):
                # Filter out __list__ sentinel
                p_clean = [x for x in p if x != '__list__']
                if len(p_clean) >= 2:
                    result.append((p_clean[0], p_clean[1]))
                elif len(p_clean) == 1:
                    result.append((p_clean[0], ':any'))
            elif isinstance(p, str) and not p.startswith(':') and p != '__list__':
                result.append((p, ':any'))
        return result

    def _call_positional(self, fn_val: Any, args: list) -> Any:
        if callable(fn_val) and not isinstance(fn_val, AIRFunction):
            return fn_val(*args)
        if isinstance(fn_val, AIRFunction):
            if len(args) != len(fn_val.params):
                raise TypeError(
                    f"fn {fn_val.name}: expected {len(fn_val.params)} args, got {len(args)}"
                )
            env = fn_val.closure.child()
            for (pname, _), val in zip(fn_val.params, args):
                env.set(pname, val)
            return self._eval(fn_val.body, env)
        # Shape constructor via keyword call?
        raise TypeError(f"Not callable: {fn_val!r}")

    def _call_with_kwargs(self, fn_val: Any, kwargs: dict, env: Environment) -> Any:
        if isinstance(fn_val, AIRFunction):
            call_env = fn_val.closure.child()
            for pname, _ in fn_val.params:
                if pname not in kwargs:
                    raise TypeError(f"Missing arg {pname!r} for fn {fn_val.name}")
                call_env.set(pname, kwargs[pname])
            return self._eval(fn_val.body, call_env)
        # Could be shape constructor
        if callable(fn_val):
            return fn_val(**kwargs)
        raise TypeError(f"Not callable with kwargs: {fn_val!r}")

    def _match_pattern(self, pattern: Any, value: Any, env: Environment) -> bool:
        # Wildcard
        if pattern == '_':
            return True
        # AIRString — string literal pattern (already-parsed, self-evaluating)
        if isinstance(pattern, AIRString):
            return str(pattern) == str(value)
        # Literal match
        if isinstance(pattern, (int, float, bool, type(None))):
            return pattern == value
        if isinstance(pattern, str):
            if pattern.startswith(':'):
                # Keyword literal OR option/result tag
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
            # Filter parser artifact
            pat = [p for p in pattern if p != '__list__']
            if not pat:
                return isinstance(value, list) and len(value) == 0
            # Shape destructure: (ShapeName :field pat ...)
            if isinstance(pat[0], str) and pat[0][0].isupper():
                if not isinstance(value, AIRShape) or value.type_name != pat[0]:
                    return False
                i = 1
                while i < len(pat) - 1:
                    fname = pat[i][1:]  # strip ':'
                    fpat = pat[i+1]
                    if fname not in value.fields:
                        return False
                    sub_env = env
                    if not self._match_pattern(fpat, value.fields[fname], sub_env):
                        return False
                    i += 2
                return True
            # Option/Result tags: (:some pat) (:ok pat) (:err pat)
            if isinstance(pat[0], str) and pat[0].startswith(':'):
                tag = pat[0]
                if tag == ':some':
                    if not isinstance(value, AIROption) or not value.has_value:
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':ok':
                    if not isinstance(value, AIRResult) or not value.is_ok:
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':err':
                    if not isinstance(value, AIRResult) or value.is_ok:
                        return False
                    return self._match_pattern(pat[1], value.value, env)
                if tag == ':none':
                    return isinstance(value, AIROption) and not value.has_value
                return False
            # List pattern [p1 p2 ...]
            if not isinstance(value, list) or len(value) != len(pat):
                return False
            return all(self._match_pattern(p, v, env) for p, v in zip(pat, value))
        return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run_file(path: str):
    with open(path) as f:
        src = f.read()
    interp = Interpreter()
    try:
        result = interp.eval_program(src)
        if result is not None:
            print(result)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def repl():
    import readline  # noqa
    interp = Interpreter()
    print("AIR REPL — type (quit) or Ctrl-D to exit")
    while True:
        try:
            line = input("air> ")
        except (EOFError, KeyboardInterrupt):
            break
        if line.strip() in ('(quit)', 'quit', ''):
            continue
        try:
            result = interp.eval_program(line)
            if result is not None:
                print(f"=> {result!r}")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == '__main__':
    if len(sys.argv) > 1:
        run_file(sys.argv[1])
    else:
        repl()
