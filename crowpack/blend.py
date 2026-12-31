"""CrowDraw layer blend functions for template and brush previews."""

import numpy as np
from PIL import Image


def _lum(rgb):
    return (rgb @ np.array([.3, .59, .11], dtype=np.float32))[..., None]


def _sat(rgb):
    return np.max(rgb, axis=-1, keepdims=True) - np.min(rgb, axis=-1, keepdims=True)


def _set_sat(rgb, target):
    low = np.min(rgb, axis=-1, keepdims=True)
    span = _sat(rgb)
    return np.where(span > 1e-5, (rgb - low) * target / np.maximum(span, 1e-5), 0)


def _set_lum(rgb, target):
    rgb = rgb + target - _lum(rgb)
    low, high = np.min(rgb, axis=-1, keepdims=True), np.max(rgb, axis=-1, keepdims=True)
    rgb = np.where(low < 0, target + (rgb-target)*target / np.maximum(target-low, 1e-5), rgb)
    return np.where(high > 1, target + (rgb-target)*(1-target) / np.maximum(high-target, 1e-5), rgb)


def _burn(b, s):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(b >= 1, 1, np.where(s <= 0, 0, 1 - np.minimum(1, (1-b)/s)))


def _dodge(b, s):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(b <= 0, 0, np.where(s >= 1, 1, np.minimum(1, b/(1-s))))


def _hard(b, s):
    return np.where(s <= .5, b*2*s, 1-(1-b)*(2-2*s))


def _soft(b, s):
    d = np.where(b <= .25, ((16*b-12)*b+4)*b, np.sqrt(b))
    return np.where(s <= .5, b-(1-2*s)*b*(1-b), b+(2*s-1)*(d-b))


def _divide(b, s):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(s <= 0, 1, np.minimum(1, b/s))


_MODES = {
    "multiply": np.multiply,
    "darken": np.minimum,
    "colorBurn": _burn,
    "linearBurn": lambda b, s: np.maximum(b+s-1, 0),
    "darkerColor": lambda b, s: np.where(_lum(s) < _lum(b), s, b),
    "lighten": np.maximum,
    "screen": lambda b, s: b+s-b*s,
    "colorDodge": _dodge,
    "add": lambda b, s: np.minimum(b+s, 1),
    "lighterColor": lambda b, s: np.where(_lum(s) > _lum(b), s, b),
    "overlay": lambda b, s: _hard(s, b),
    "softLight": _soft,
    "hardLight": _hard,
    "vividLight": lambda b, s: np.where(s <= .5, _burn(b, 2*s), _dodge(b, 2*s-1)),
    "linearLight": lambda b, s: np.clip(b+2*s-1, 0, 1),
    "pinLight": lambda b, s: np.where(s <= .5, np.minimum(b, 2*s), np.maximum(b, 2*s-1)),
    "hardMix": lambda b, s: b+s >= 1,
    "difference": lambda b, s: abs(b-s),
    "exclusion": lambda b, s: b+s-2*b*s,
    "subtract": lambda b, s: np.maximum(b-s, 0),
    "divide": _divide,
    "hue": lambda b, s: _set_lum(_set_sat(s, _sat(b)), _lum(b)),
    "saturation": lambda b, s: _set_lum(_set_sat(b, _sat(s)), _lum(b)),
    "color": lambda b, s: _set_lum(s, _lum(b)),
    "luminosity": lambda b, s: _set_lum(b, _lum(s)),
}


def composite(canvas, image, mode):
    """Composite a same-sized RGBA image onto a preview canvas."""
    if mode == "normal":
        return Image.alpha_composite(canvas, image)
    base = np.asarray(canvas, dtype=np.float32) / 255
    stroke = np.asarray(image, dtype=np.float32) / 255
    b, s = base[..., :3], stroke[..., :3]
    ba, sa = base[..., 3:], stroke[..., 3:]
    blended = _MODES[mode](b, s)
    rgb = s * sa * (1-ba) + sa * ba * blended + b * ba * (1-sa)
    alpha = sa + ba * (1-sa)
    straight = np.divide(rgb, alpha, out=np.zeros_like(rgb), where=alpha > 0)
    return Image.fromarray(np.rint(np.clip(np.concatenate((straight, alpha), axis=-1), 0, 1)*255).astype(np.uint8))
