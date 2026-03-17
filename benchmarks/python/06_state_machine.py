# Benchmark 6: Simple lexer state machine — tokenize arithmetic expressions
from dataclasses import dataclass


@dataclass
class Token:
    kind: str
    val: str

    def __repr__(self):
        return f"{self.kind}:{self.val}"


def tokenize_expr(input_str: str) -> list[Token]:
    tokens = []
    i = 0
    while i < len(input_str):
        c = input_str[i]
        if c.isspace():
            i += 1
        elif c in '+-*/':
            tokens.append(Token(kind='op', val=c))
            i += 1
        elif c == '(':
            tokens.append(Token(kind='lparen', val='('))
            i += 1
        elif c == ')':
            tokens.append(Token(kind='rparen', val=')'))
            i += 1
        elif c.isdigit():
            j = i
            while j < len(input_str) and input_str[j].isdigit():
                j += 1
            tokens.append(Token(kind='num', val=input_str[i:j]))
            i = j
        else:
            i += 1
    return tokens


tokens = tokenize_expr("12 + 34 * (5 - 2)")
print(tokens)
