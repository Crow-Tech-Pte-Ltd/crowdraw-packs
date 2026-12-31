"""Parse and evaluate format 1 formulas with double-precision NumPy operations."""

import math
import re

import numpy as np


CONSTANTS = {"pi": math.pi, "tau": math.tau, "e": math.e, "phi": (1 + math.sqrt(5)) / 2}
VARIABLES = frozenset((*CONSTANTS, "seed", "t", "p", "i", "n"))
IDENTIFIER = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
TOKEN = re.compile(
    r"\s*(?:(?P<num>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)"
    r"|(?P<name>[a-zA-Z_][a-zA-Z_0-9]*)|(?P<op><=|>=|==|!=|[+*/%^<>()?,:\-]))"
)
MASK = (1 << 64) - 1


class FormulaError(ValueError):
    """A formula cannot be parsed or uses a name outside its scope."""


def mix64(z):
    z = np.asarray(z, dtype=np.uint64)
    with np.errstate(over="ignore"):
        z = z + np.uint64(0x9E3779B97F4A7C15)
        z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return z ^ (z >> np.uint64(31))


def rand(x, seed=0):
    bits = (np.asarray(x, dtype=np.float64) + 0.0).view(np.uint64)
    h = mix64(bits ^ mix64(int(seed) & MASK))
    return (h >> np.uint64(11)).astype(np.float64) / (1 << 53)


def mix(a, b, u):
    return a + (b - a) * u


def _fade(u):
    return u * u * (3 - 2 * u)


def noise(x, y=None, seed=0):
    x = np.asarray(x, dtype=np.float64)
    kx = np.floor(x)
    u = _fade(x - kx)
    if y is None:
        return mix(rand(kx, seed) * 2 - 1, rand(kx + 1, seed) * 2 - 1, u)
    y = np.asarray(y, dtype=np.float64)
    ky = np.floor(y)
    v = _fade(y - ky)

    def row(j):
        return mix(rand(kx + j * 57.31, seed) * 2 - 1,
                   rand((kx + 1) + j * 57.31, seed) * 2 - 1, u)

    return mix(row(ky), row(ky + 1), v)


def _round(x):
    fraction, whole = np.modf(x)
    return whole + np.copysign(np.abs(fraction) >= 0.5, x)


def _smoothstep(a, b, x):
    return _fade(np.clip(np.divide(x - a, b - a), 0, 1))


FUNCTIONS = {name: (1, getattr(np, name)) for name in (
    "sin", "cos", "tan", "sinh", "cosh", "tanh", "sqrt", "abs", "sign", "floor", "ceil", "exp", "log"
)}
FUNCTIONS.update({
    "asin": (1, np.arcsin), "acos": (1, np.arccos), "atan": (1, np.arctan),
    "atan2": (2, np.arctan2), "round": (1, _round), "fract": (1, lambda x: x - np.floor(x)),
    "pow": (2, np.power), "hypot": (2, np.hypot), "min": (2, np.minimum), "max": (2, np.maximum),
    "mod": (2, np.mod), "clamp": (3, np.clip), "mix": (3, mix),
    "step": (2, lambda edge, x: np.greater_equal(x, edge).astype(float)),
    "smoothstep": (3, _smoothstep), "rand": (1, rand), "noise": ((1, 2), noise),
})
OPERATORS = {
    "+": np.add, "-": np.subtract, "*": np.multiply, "/": np.divide, "%": np.fmod, "^": np.power,
    "<": np.less, "<=": np.less_equal, ">": np.greater, ">=": np.greater_equal,
    "==": np.equal, "!=": np.not_equal,
}


def _tokens(source):
    end = len(source.rstrip())
    pos = 0
    while pos < end:
        match = TOKEN.match(source, pos)
        if match is None:
            raise FormulaError(f"unexpected character at column {pos + 1}")
        yield match.lastgroup, match[match.lastgroup]
        pos = match.end()
    yield "end", ""


MAX_DEPTH = 64  # brackets, arguments, signs, powers and choices inside one another, as in the app


class _Parser:
    def __init__(self, source, names):
        self.depth = 0
        self.tokens = iter(_tokens(source))
        self.kind, self.value = next(self.tokens)
        self.names = names

    def take(self):
        value = self.value
        self.kind, self.value = next(self.tokens, ("end", ""))
        return value

    def expect(self, value):
        if self.value != value:
            raise FormulaError(f"expected {value!r}, found {self.value or 'end of formula'!r}")
        self.take()

    def nested(self, part):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise FormulaError(f"nested more than {MAX_DEPTH} deep")
        tree = part()
        self.depth -= 1
        return tree

    def expression(self):
        test = self.compare()
        if self.value != "?":
            return test
        self.take()
        yes = self.nested(self.expression)
        self.expect(":")
        return "if", test, yes, self.nested(self.expression)

    def chain(self, operand, operators):
        first = operand()
        terms = []
        while self.value in operators:
            op = self.take()
            terms.append((op, operand()))
        return ("chain", first, terms) if terms else first

    def compare(self):
        return self.chain(self.sum, ("<", "<=", ">", ">=", "==", "!="))

    def sum(self):
        return self.chain(self.product, ("+", "-"))

    def product(self):
        return self.chain(self.unary, ("*", "/", "%"))

    def unary(self):
        if self.value in ("+", "-"):
            return "unary", self.take(), self.nested(self.unary)
        base = self.atom()
        if self.value == "^":
            self.take()
            return "power", base, self.nested(self.unary)
        return base

    def atom(self):
        kind, value = self.kind, self.take()
        if kind == "num":
            number = float(value)
            if not math.isfinite(number):
                raise FormulaError("number must be finite")
            return "num", number
        if value == "(":
            tree = self.nested(self.expression)
            self.expect(")")
            return tree
        if kind != "name":
            raise FormulaError(f"expected a number, name or '(', found {value or 'end of formula'!r}")
        if self.value != "(":
            if value not in self.names:
                raise FormulaError(f"unknown name {value!r}")
            return "name", value
        if value not in FUNCTIONS:
            raise FormulaError(f"unknown function {value!r}")
        self.take()
        args = [self.nested(self.expression)] if self.value != ")" else []
        while self.value == ",":
            self.take()
            args.append(self.nested(self.expression))
        self.expect(")")
        arity = FUNCTIONS[value][0]
        if len(args) not in (arity if isinstance(arity, tuple) else (arity,)):
            suffix = "argument" if arity == 1 else "arguments"
            expected = arity if isinstance(arity, int) else "1 or 2"
            raise FormulaError(f"{value} takes {expected} {suffix}")
        return "call", value, args


def _evaluate(tree, values, seed):
    kind, *data = tree
    if kind == "num":
        return data[0]
    if kind == "name":
        return values[data[0]]
    if kind == "unary":
        number = _evaluate(data[1], values, seed)
        return -number if data[0] == "-" else number
    if kind == "power":
        return np.power(*(_evaluate(node, values, seed) for node in data))
    if kind == "if":
        test = _evaluate(data[0], values, seed)
        if np.ndim(test) == 0:
            return _evaluate(data[1] if test != 0 else data[2], values, seed)
        return np.where(test != 0, _evaluate(data[1], values, seed), _evaluate(data[2], values, seed))
    if kind == "chain":
        result = _evaluate(data[0], values, seed)
        for op, node in data[1]:
            result = OPERATORS[op](result, _evaluate(node, values, seed))
            if op in ("<", "<=", ">", ">=", "==", "!="):
                result = np.asarray(result, dtype=float)
        return result
    name, args = data
    kwargs = {"seed": seed} if name in ("rand", "noise") else {}
    return FUNCTIONS[name][1](*(_evaluate(node, values, seed) for node in args), **kwargs)


class Formula:
    """Compile a formula once and evaluate it over scalars or broadcast arrays."""

    def __init__(self, source, names=()):
        if not isinstance(source, str) or not source.strip() or len(source) > 2000:
            raise FormulaError("formula must have 1 to 2000 characters")
        parser = _Parser(source, VARIABLES | frozenset(names))
        self.tree = parser.expression()
        if parser.kind != "end":
            raise FormulaError(f"unexpected token {parser.value!r}")

    def __call__(self, values=None, *, seed=0):
        env = {**CONSTANTS, **{k: np.asarray(v, dtype=np.float64) for k, v in (values or {}).items()}}
        env["seed"] = float(seed)
        with np.errstate(all="ignore"):
            return _evaluate(self.tree, env, seed)


VECTORS = (
    ("-2 ^ 2", 0), ("2 ^ 3 ^ 2", 0), ("2 ^ -3", 0), ("(2 + 3) * 4", 0),
    ("-5 % 3", 0), ("mod(-5, 3)", 0), ("mod(0.35, 0.01)", 0), ("3 < 4 ? 7 : 9", 0), ("1 == 0 ? 3 : 1 != 2 ? 5 : 6", 0),
    ("sin(pi / 6)", 0), ("atan2(1, -1)", 0), ("round(-2.5)", 0), ("fract(-2.25)", 0),
    ("clamp(4, 0, 1)", 0), ("mix(2, 6, 0.25)", 0), ("step(0.5, 0.5)", 0),
    ("smoothstep(0, 1, 0.25)", 0), ("rand(0)", 0), ("rand(-0.0)", 0),
    ("rand(1.25)", 42), ("rand(-1.25)", 42), ("rand(1.25)", 18446744073709551615),
    ("noise(-0.25)", 7), ("noise(1.25, -2.5)", 7), ("noise(0, 0)", 0),
)


def vector_table():
    lines = [f"{'Formula':<32} {'Seed':>20}  Result"]
    for expression, seed in VECTORS:
        lines.append(f"{expression:<32} {seed:>20}  {float(Formula(expression)(seed=seed)):.17g}")
    return "\n".join(lines)
