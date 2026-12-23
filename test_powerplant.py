#!/usr/bin/python3
"""Headless regression checks for the approximate C172S powerplant."""
import math
import unittest

from engine import PistonEngine
from propeller import FixedPitchProp


class PowerplantTests(unittest.TestCase):
  def settle(self, engine, speed, throttle=1.0, mixture=1.0, rho=1.225,
             fuel=100.0, start=True, seconds=30):
    for i in range(round(seconds/engine.delta_t)):
      rpm, thrust, flow, egt = engine.update(
          speed, throttle, mixture, start and i == 0, rho, 0, fuel)
    return rpm, thrust, flow, egt

  def test_static_and_rated_power(self):
    e = PistonEngine(0.1)
    rpm, thrust, flow, _ = self.settle(e, 0.0)
    self.assertTrue(2300 < rpm < 2400)
    self.assertTrue(2700 < thrust < 3500)
    rpm, thrust, flow, _ = self.settle(e, 65.0)
    self.assertTrue(2650 < rpm < 2750)
    self.assertAlmostEqual(e.shaft_power/1000, 134.2, delta=3.0)
    self.assertTrue(0.70 < thrust*65/e.shaft_power < 0.85)
    self.assertTrue(12 < flow*0.45359237/0.72/3.78541 < 16)

  def test_idle_and_windmill(self):
    e = PistonEngine(0.1)
    rpm, _, _, _ = self.settle(e, 0.0, throttle=0.0)
    self.assertTrue(550 < rpm < 700)
    rpm, thrust, flow, _ = self.settle(e, 35.0, mixture=0.0, start=False)
    self.assertFalse(e.running)
    self.assertTrue(rpm > 0 and thrust < 0 and e.shaft_power < 0)
    self.assertEqual(flow, 0)
    rpm, _, _, _ = self.settle(e, 35.0, start=False)
    self.assertTrue(e.running and rpm > 2000)
    rpm, _, flow, _ = self.settle(e, 0.0, fuel=0)
    self.assertEqual(rpm, 0)
    self.assertEqual(flow, 0)

  def test_prop_power_balance_and_zero_rpm(self):
    p = FixedPitchProp()
    for rpm in (0, 1, 500, 1000, 2700, 3200):
      for v in range(0, 101):
        thrust, torque, power = p.update(rpm, v, 1.225)
        self.assertTrue(all(math.isfinite(x) for x in (thrust, torque, power)))
        # Useful axial power cannot exceed shaft power in either direction.
        self.assertGreaterEqual(power-thrust*v, -1e-8)
    thrust, torque, power = p.update(0, 35, 1.225)
    self.assertTrue(thrust < 0 and torque < 0 and power == 0)

  def test_altitude_and_timestep(self):
    e = PistonEngine(0.1)
    self.settle(e, 65)
    sea_power = e.shaft_power
    self.settle(e, 65, rho=0.9, mixture=0.9/1.225)
    self.assertAlmostEqual(e.shaft_power/sea_power, 0.9/1.225, delta=0.03)
    fine = PistonEngine(0.025)
    rpm, thrust, flow, _ = self.settle(fine, 38)
    coarse = PistonEngine(0.1)
    rpm2, thrust2, flow2, _ = self.settle(coarse, 38)
    self.assertAlmostEqual(rpm, rpm2, places=5)
    self.assertAlmostEqual(thrust, thrust2, places=5)


if __name__ == '__main__':
  unittest.main()
