#!/usr/bin/python3
"""Headless checks of the ground effect correction."""
import math
import unittest

from ground_effect import GroundEffectModel
import wing_tables


class GroundEffectTests(unittest.TestCase):
  def setUp(self):
    self.ge = GroundEffectModel()
    self.span, self.area, self.mac = 11.0, 16.17, 1.49

  def evaluate(self, height=1.05, bank=0, alpha=7, beta=0, cl=1.0):
    r = math.radians(bank)
    attitude = ((1, 0, 0), (0, math.cos(r), math.sin(r)),
                (0, -math.sin(r), math.cos(r)))
    return self.ge.evaluate(height, attitude, self.span, self.area, self.mac,
                            math.radians(alpha), math.radians(beta), cl)

  def test_induced_drag_reference_and_monotonicity(self):
    for ratio, reduction in ((.1, .476), (.25, .235), (1, .014)):
      self.assertAlmostEqual(1-self.ge.induced_factor(ratio*self.span, self.span),
                             reduction, delta=.015)
    factors = [self.ge.induced_factor(i*.01*self.span, self.span) for i in range(300)]
    self.assertTrue(all(0 <= f <= 1 for f in factors))
    self.assertTrue(all(a <= b for a, b in zip(factors, factors[1:])))

  def test_high_wing_and_asymptote(self):
    near = self.evaluate()
    self.assertAlmostEqual(near.wing_height, 1.70)
    self.assertGreater(near.dcl, 0)
    self.assertLess(near.dcd, 0)
    self.assertLess(near.dcm, 0)
    self.assertGreater(near.dcl, self.evaluate(height=4).dcl)
    far = self.evaluate(height=100)
    for d in (far.dcl, far.dcd, far.dcm, far.droll, far.dyaw):
      self.assertAlmostEqual(d, 0, places=6)

  def test_profile_drag_unmodified(self):
    zero = self.evaluate(cl=0)
    self.assertEqual((zero.dcl, zero.dcd, zero.dcm), (0, 0, 0))
    k = self.area/(math.pi*self.ge.oswald_efficiency*self.span**2)
    near = self.evaluate()
    phi = near.induced_factor
    cl_wing = 1/(1-self.ge.lift_slope*k*(1-phi))
    self.assertAlmostEqual(k+near.dcd, phi*k*cl_wing**2)
    # Whole-aircraft drag is baseline profile drag plus new induced drag.
    for a in range(-10, 11):
      for flap in (0, 1/3, 2/3, 1):
        cl, cd, _ = (c+flap*d for c,d in zip(
            wing_tables.clean_tab[180+a], wing_tables.flap30_delta_tab[180+a]))
        g = self.evaluate(alpha=a, cl=cl)
        self.assertGreater(cd+g.dcd, 0)

  def test_asymmetric_wing_height(self):
    level = self.evaluate()
    self.assertEqual((level.droll, level.dyaw), (0, 0))
    right = self.evaluate(bank=10)
    left = self.evaluate(bank=-10)
    self.assertLess(right.droll, 0)
    self.assertAlmostEqual(left.droll, -right.droll)
    self.assertAlmostEqual(left.dyaw, -right.dyaw)
    self.assertAlmostEqual(left.dcl, right.dcl)

  def test_stall_and_reverse_flight_fade(self):
    for kwargs in (dict(alpha=20), dict(alpha=180), dict(beta=40), dict(bank=180)):
      g = self.evaluate(**kwargs)
      self.assertEqual((g.dcl, g.dcd, g.dcm, g.droll, g.dyaw), (0, 0, 0, 0, 0))
    self.assertGreater(self.evaluate(alpha=10).dcl, self.evaluate(alpha=15).dcl)
    negative = self.evaluate(cl=-1)
    self.assertLess(negative.dcl, 0)
    self.assertGreater(negative.dcm, 0)


if __name__ == '__main__':
  unittest.main()
