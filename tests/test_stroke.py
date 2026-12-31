import math
import unittest

import numpy as np
from PIL import Image

from crowpack.bend import bends
from crowpack.stroke import render, spline, stamps


LINE = [(24, 34, .2), (75, 34, .65), (145, 28, 1)]
BASE = {"pressureSize": 0, "spacing": 0.6, "tip": "square"}


def alpha(image):
    return np.asarray(image)[..., 3]


class StrokeTests(unittest.TestCase):
    def test_catmull_rom_and_first_dab_direction(self):
        curve = spline([(0, 0), (10, 14), (20, 0)])
        self.assertGreater(len(curve), 20)
        np.testing.assert_array_equal(curve[[0, -1]], [[0, 0], [20, 0]])
        path = [(5, 5), (5, 60)]
        brush = {"pressureSize": 0, "rotationMode": "followStroke"}
        first = next(stamps(brush, path, 15, (0, 0, 0)))
        self.assertEqual(first[4], 0)
        first = next(stamps({**brush, "startsAlongStroke": True}, path, 15, (0, 0, 0)))
        self.assertAlmostEqual(first[4], math.pi/2)
        azimuth = next(stamps({"rotationMode": "azimuth"}, [(2, 2, 1, 1, .8, 0, .1)], 15, (0, 0, 0)))
        self.assertAlmostEqual(azimuth[4], .9)

    def test_spacing_and_seeded_jitters(self):
        brush = {**BASE, "spacing": .5, "stampCount": 2, "tipOrder": "sequence"}
        path = [(5, 10), (45, 10)]
        dabs = list(stamps(brush, path, 20, (.6, .4, .2), frames=3))
        self.assertEqual(len(dabs), 10)
        np.testing.assert_allclose([d[0] for d in dabs], np.repeat([5, 15, 25, 35, 45], 2))
        self.assertEqual([d[-1] for d in dabs], [0, 1, 2]*3+[0])
        brush.update(spacingJitter=.25, stampCountJitter=.5, scatter=.3, sizeJitter=.4, opacityJitter=.2,
                     rotationMode="random", rotationJitter=.3, randomFlip=True, tipOrder="random",
                     hueJitter=.6, saturationJitter=.4, brightnessJitter=.4, strokeHueJitter=.4)
        one = list(stamps(brush, path, 20, (.6, .4, .2), frames=4, seed=500))
        two = list(stamps(brush, path, 20, (.6, .4, .2), frames=4, seed=500))
        self.assertEqual(one, two)
        self.assertNotEqual(one, list(stamps(brush, path, 20, (.6, .4, .2), frames=4, seed=501)))
        self.assertGreater(len({dab[-1] for dab in one}), 1)
        self.assertGreater(len({dab[7] for dab in one}), 1)
        self.assertTrue(any(dab[2] < 0 or dab[3] < 0 for dab in one))

    def test_pressure_dynamics_taper_and_falloff(self):
        brush = {**BASE, "pressureSize": .8, "pressureOpacity": .7, "pressureFlow": .75, "pressureGamma": 2,
                 "pencilTaperEnd": 1, "taperOpacity": .95}
        dabs = list(stamps(brush, LINE, 24, (0, 0, 0)))
        p = .2**2
        self.assertAlmostEqual(dabs[0][2], 24*(1-.8*(1-p)))
        self.assertAlmostEqual(dabs[0][5], (1-.7*(1-p))*(1-.75*(1-p)))
        self.assertLess(dabs[-1][5], dabs[-3][5])
        startup = list(stamps({**BASE, "pencilTaperStart": 1, "taperOpacity": 1}, LINE, 24, (0, 0, 0)))
        self.assertEqual(startup[0][5], 0)
        fade = list(stamps({**BASE, "falloff": 1}, LINE, 24, (0, 0, 0)))
        self.assertGreater(fade[1][5], fade[-1][5])

    def test_procedural_tip_alpha_and_accumulation(self):
        path = [(30, 30)]
        args = dict(path=path, size=(61, 61), diameter=26)
        square = alpha(render(BASE, **args))
        round_tip = alpha(render({**BASE, "tip": "round"}, **args))
        soft = alpha(render({**BASE, "tip": "round", "hardness": .1}, **args))
        self.assertGreater(square.sum(), round_tip.sum())
        self.assertGreater(round_tip.sum(), soft.sum())
        over = alpha(render({**BASE, "stampCount": 2, "flow": .5, "accumulation": "over"}, **args))
        maximum = alpha(render({**BASE, "stampCount": 2, "flow": .5, "accumulation": "max"}, **args))
        self.assertEqual(over[30, 30], 191)
        self.assertEqual(maximum[30, 30], 128)

    def test_texture_encodings_grain_and_edges(self):
        args = dict(size=(110, 90), diameter=30, path=[(40, 40)], colour="#A04020")
        grey = Image.new("L", (32, 32), 255)
        red = Image.new("RGBA", (32, 32), (235, 32, 24, 255))
        shaded = Image.new("RGB", (32, 32), (255, 185, 0))
        plain = render(BASE, shape=grey, **args)
        self.assertEqual(plain.getpixel((40, 40))[:3], (160, 64, 32))
        coloured = render({**BASE, "tipStyle": "colour"}, shape=red, **args)
        self.assertEqual(coloured.getpixel((40, 40))[:3], (235, 32, 24))
        light = render({**BASE, "tipStyle": "shaded"}, shape=shaded, **args)
        self.assertGreater(light.getpixel((40, 40))[0], 160)
        grain = Image.fromarray(np.tile(np.linspace(30, 230, 32).astype(np.uint8), (32, 1)))
        textured = render({**BASE, "grainBlend": "multiply"}, shape=grey, grain=grain, **args)
        moving = render({**BASE, "grainBlend": "height", "grainMode": "moving", "grainFollowsSize": True},
                        shape=grey, grain=grain, **args)
        self.assertLess(alpha(textured).sum(), alpha(plain).sum())
        self.assertFalse(np.array_equal(alpha(moving), alpha(textured)))
        outline = render({**BASE, "edgeWidth": .15, "edgeInterior": "clear"}, **args)
        self.assertEqual(outline.getpixel((40, 40))[3], 0)
        self.assertGreater(alpha(outline).sum(), 0)

    def test_bending_trim_joins_without_gaps_or_overlaps(self):
        brush = {"pressureSize": 0, "rotationMode": "followStroke", "startsAlongStroke": True, "shapeTexture": "tip.png",
                 "spacing": 1, "flow": .5, "bendsAlongStroke": True}
        self.assertTrue(bends(brush))
        for change in ({"rotationMode": "random"}, {"rotationJitter": .2}, {"wetMix": True}, {"shapeTexture": None}, {"bendsAlongStroke": False}):
            self.assertFalse(bends({**brush, **change}))
        turn = np.linspace(-1.9, 1.9, 60)
        path = np.column_stack((150 + 90*np.sin(turn), 150 - 90*np.cos(turn)))
        args = dict(size=(300, 300), path=path, diameter=50, shape=Image.new("L", (32, 32), 255))
        yy, xx = np.mgrid[0:300, 0:300] + .5
        inside = (np.abs(np.hypot(xx - 150, yy - 150) - 90) < 22) & (np.abs(np.arctan2(xx - 150, 150 - yy)) < 1.3)
        self.assertEqual(set(np.unique(alpha(render(brush, **args))[inside])), {128})
        straight = alpha(render({**brush, "bendsAlongStroke": False}, **args))[inside]
        self.assertLess(straight.min(), 128)
        self.assertGreater(straight.max(), 128)

    def test_bending_trim_mitres_a_corner_and_survives_a_tap(self):
        brush = {"pressureSize": 0, "rotationMode": "followStroke", "shapeTexture": "tip.png", "spacing": .5, "accumulation": "max",
                 "bendsAlongStroke": True}
        shape = Image.new("L", (32, 32), 255)
        ends = np.array([(40, 60), (180, 60), (180, 200)], dtype=float)
        path = np.concatenate([np.linspace(a, b, 40, endpoint=False) for a, b in zip(ends, ends[1:])] + [ends[-1:]])
        corner = alpha(render(brush, size=(260, 240), path=path, diameter=60, shape=shape))
        self.assertEqual(corner[62:86, 60:206].min(), 255)
        self.assertEqual(corner[92:, :146].max(), 0)
        tap = alpha(render(brush, size=(100, 100), path=[(50, 50)], diameter=40, shape=shape))
        self.assertEqual(tap[34:66, 34:66].min(), 255)
        self.assertEqual(tap[:, 74:].max(), 0)
