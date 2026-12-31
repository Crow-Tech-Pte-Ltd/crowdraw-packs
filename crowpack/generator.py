"""Run generator paths at their default controls or an artist's supplied values."""

from dataclasses import dataclass

import numpy as np

from .formula import FUNCTIONS, IDENTIFIER, VARIABLES, Formula, FormulaError


@dataclass
class DrawingPath:
    points: np.ndarray
    width: float
    closed: bool
    fill: bool
    smooth: bool


class GeneratorError(ValueError):
    def __init__(self, field, message):
        super().__init__(message)
        self.field = field


def _compile(source, names, field):
    try:
        return Formula(source, names)
    except (FormulaError, RecursionError) as exc:
        raise GeneratorError(field, str(exc)) from exc


def _count(formula, values, seed, low, high, field):
    try:
        result = float(formula(values, seed=seed))
    except RecursionError as exc:
        raise GeneratorError(field, "formula nesting is too deep") from exc
    if not low <= result <= high:
        raise GeneratorError(field, f"must evaluate to {low} to {high} at these controls")
    return int(np.floor(result + 0.5))


def prepare(generator, *, controls=None, seed=0):
    cover = {}
    for index, control in enumerate(generator["controls"]):
        key = control["id"]
        field = f"controls[{index}]"
        if key in cover or key in VARIABLES or key in FUNCTIONS:
            raise GeneratorError(f"{field}.id", f"duplicate or reserved name {key!r}")
        if not control["min"] <= control["default"] <= control["max"]:
            raise GeneratorError(f"{field}.default", "must be between min and max")
        cover[key] = (controls or {}).get(key, control["default"])

    total = 0
    plans = []
    initial = {**cover, "t": 0, "p": 0, "i": 0, "n": 0}
    for index, path in enumerate(generator["paths"]):
        prefix = f"paths[{index}]"
        repeat_formula = _compile(path.get("repeat", "1"), cover, f"{prefix}.repeat")
        repeats = _count(repeat_formula, initial, seed, 0, 2000, f"{prefix}.repeat")
        values = {**initial, "n": repeats}
        points_formula = _compile(path["points"], cover, f"{prefix}.points")
        names = set(cover)
        bindings = []
        for j, (name, source) in enumerate(path.get("let", ())):
            field = f"{prefix}.let[{j}]"
            if not IDENTIFIER.fullmatch(name) or name in names or name in VARIABLES or name in FUNCTIONS:
                raise GeneratorError(f"{field}[0]", f"invalid, duplicate or reserved name {name!r}")
            bindings.append((name, _compile(source, names, f"{field}[1]")))
            names.add(name)
        formulas = [
            _compile(path.get(key, "1"), names, f"{prefix}.{key}") for key in ("x", "y", "width", "when")
        ]
        visible = []
        _, _, width, when = formulas
        for copy in range(repeats):
            local = {**values, "i": copy}
            count = _count(points_formula, local, seed, 2, 5000, f"{prefix}.points")
            for name, formula in bindings:
                local[name] = formula(local, seed=seed)
            if when(local, seed=seed) != 0:
                total += count
                if total > 60_000:
                    raise GeneratorError(prefix, "drawing exceeds 60,000 points at these controls")
                visible.append((copy, count, float(width(local, seed=seed))))
        plans.append((path, repeats, visible, bindings, formulas[:2]))
    return cover, plans


def drawing(generator, *, controls=None, seed=0):
    """Yield one vectorised drawing path per visible copy."""
    cover, plans = prepare(generator, controls=controls, seed=seed)
    for path, repeats, copies, bindings, (fx, fy) in plans:
        closed = path.get("closed", False)
        for index, count, stroke_width in copies:
            points = np.arange(count, dtype=np.float64)
            values = {**cover, "t": points / (count if closed else count - 1),
                      "p": points, "i": index, "n": repeats}
            for name, formula in bindings:
                values[name] = formula(values, seed=seed)
            x, y = (np.broadcast_to(formula(values, seed=seed), (count,)) for formula in (fx, fy))
            yield DrawingPath(np.stack((x, y), axis=-1), stroke_width, closed, path.get("fill", False),
                              path.get("smooth", True))
