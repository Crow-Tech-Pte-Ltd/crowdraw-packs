import math
import struct
import unittest

import numpy as np

from crowpack.formula import Formula, FormulaError, VECTORS, rand, noise, vector_table
from crowpack.generator import drawing


def scalar_rand(x, seed):
    def split(z):
        mask = (1 << 64)-1
        z = (z + 0x9E3779B97F4A7C15) & mask
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
        return z ^ (z >> 31)

    bits = int.from_bytes(struct.pack(">d", x + 0.0), "big")
    return (split(bits ^ split(seed)) >> 11) / 9007199254740992


def scalar_noise(x, seed, y=None):
    def smooth_mix(start, end, u):
        factor = u*u*(3-2*u)
        return start + (end-start)*factor

    k = math.floor(x)
    if y is None:
        return smooth_mix(2*scalar_rand(k, seed)-1, 2*scalar_rand(k+1, seed)-1, x-k)
    j = math.floor(y)

    def row(ky):
        values = [2*scalar_rand(kx+ky*57.31, seed)-1 for kx in (k, k+1)]
        return smooth_mix(*values, x-k)

    return smooth_mix(row(j), row(j+1), y-j)


class FormulaTests(unittest.TestCase):
    def test_vectors(self):
        expected = [-4, 512, .125, 20, -2, 1, math.fmod(.35, .01), 7, 5, .5, 3*math.pi/4, -3, .75, 1, 3, 1, .15625,
                    .65244848637403219, .65244848637403219, .41605926775821445, .58944204119607813,
                    .76729111638118341, .21916296899954002, -.21938754103780117, .30489697274806438]
        self.assertEqual(len(vector_table().splitlines()), len(expected) + 1)
        for i, ((source, seed), wanted) in enumerate(zip(VECTORS, expected)):
            with self.subTest(source=source, seed=seed):
                value = float(Formula(source)(seed=seed))
                if i < 17:
                    self.assertAlmostEqual(value, wanted, places=15)
                else:
                    self.assertEqual(value.hex(), wanted.hex())

    def test_rand_and_noise_match_independent_bit_vectors(self):
        x = np.array([-3.875, -1.27, -.5, -.0, 0., .125, 1.25, 341.07])
        y = np.array([-71.12, 9.21, -2.61, 0., 0., .125, 1.25, 4.0])
        for seed in (0, 1, 42, 9856712153423214, (1 << 64)-1):
            np.testing.assert_array_equal(rand(x, seed), [scalar_rand(v, seed) for v in x.tolist()])
            np.testing.assert_array_equal(noise(x, seed=seed), [scalar_noise(v, seed) for v in x.tolist()])
            np.testing.assert_array_equal(noise(x, y, seed=seed),
                                          [scalar_noise(v, seed, w) for v, w in zip(x.tolist(), y.tolist())])

    def test_names_functions_and_operators(self):
        source = "p < 3 ? hypot(p, 0) + abs(-1) : (exp(log(4)) + floor(e) + ceil(phi))"
        np.testing.assert_allclose(Formula(source)({"p": [0, 1, 2, 3, 4]}), [1, 2, 3, 8, 8])
        self.assertEqual(Formula("2^3^2 + .1E+1 - +1")(), 512)
        self.assertEqual(Formula("1 > 2 ? 1/0 : 5")(), 5)
        self.assertTrue(np.isnan(Formula("sqrt(-1)")()))
        self.assertTrue(np.isinf(Formula("1/0")()))
        self.assertEqual(Formula("min(2, max(-1, pow(2, 2))) + sign(-4)")(), 1)
        self.assertEqual(Formula("asin(0)+acos(1)+atan(0)+tan(0)+sinh(0)+cosh(0)+tanh(0)")(), 1)

    def test_reports_invalid_syntax_and_scope(self):
        for source in ("", "1 @ 2", "sin()", "noise(1,2,3)", "unknown", "seed.x", "new(1)", "1 <=",
                       "4 ? 1", "1,2", "2(3)", "1e9999", " "*2001, "("*900+"1"+")"*900):
            with self.subTest(source=source[:80]), self.assertRaises(FormulaError):
                Formula(source)

    def test_nesting_stops_where_the_app_stops(self):
        for made in (lambda n: "("*n + "1" + ")"*n, lambda n: "-"*n + "1", lambda n: "abs("*n + "1" + ")"*n, lambda n: "2^"*n + "1"):
            Formula(made(64))
            with self.assertRaisesRegex(FormulaError, "64 deep"):
                Formula(made(65))

    def test_generator_point_scope_and_path_breaks(self):
        generator = {"controls": [{"id": "copies", "name": "Copies", "min": 1, "max": 8, "default": 3}],
                     "paths": [{"repeat": "copies", "points": "4", "closed": True, "when": "i != 1",
                                "width": "1+t", "let": [["a", "n+i"], ["b", "a+t"]],
                                "x": "b", "y": "p == 1 ? sqrt(-1) : t"}]}
        one, two = list(drawing(generator))
        self.assertEqual(one.width, 1)
        np.testing.assert_array_equal(one.points[:, 0], [3, 3.25, 3.5, 3.75])
        np.testing.assert_array_equal(two.points[:, 0], [5, 5.25, 5.5, 5.75])
        self.assertTrue(np.isnan(two.points[1, 1]))
