#!/usr/bin/python3
"""Headless regression checks of propeller/airframe coupling."""
import math
import unittest
from engine import PistonEngine
from prop_coupling import PropCoupling


class CouplingTests(unittest.TestCase):
  def setUp(self):
    self.c = PropCoupling()

  def wash(self, thrust=3000, torque=460, u=0, v=0, w=0, q=0, r=0, de=0):
    return self.c.tail_wash(thrust, torque, 1.93, 1.225, u, v, w,
                            q, r, de, 16.17, 1.49, 11,
                            0.43, -1.28, 0.187, 0.0147, -0.0657)

  def test_p_factor(self):
    c = self.c
    pitch, yaw = c.p_factor(2000, 2500, 1.93, 38, 0, 5)
    self.assertEqual(pitch, 0)
    self.assertLess(yaw, 0) # positive alpha -> left yaw
    self.assertAlmostEqual(c.p_factor(2000, 2500, 1.93, 38, 0, -5)[1], -yaw)
    self.assertLess(c.p_factor(2000, 2500, 1.93, 38, 5, 0)[0], 0)
    self.assertEqual(c.p_factor(2000, 2500, 1.93, 38, 0, 0), (0, 0))
    self.assertEqual(c.p_factor(-200, 1000, 1.93, 38, 0, 5), (0, 0))
    pitch, yaw = c.p_factor(2000, 100, 1.93, 5, 100, 100)
    self.assertLessEqual(math.hypot(pitch, yaw), 2000*1.93/8 + 1e-9)

  def test_gyroscopic_signs_and_no_work(self):
    q, r = 0.2, -0.3
    pitch, yaw = self.c.gyro_moments(400, q, r)
    self.assertGreater(pitch, 0)
    self.assertGreater(yaw, 0)
    self.assertAlmostEqual(q*pitch+r*yaw, 0)
    self.assertEqual(self.c.gyro_moments(0, q, r), (0, 0))

  def test_wake_momentum_and_tail_control(self):
    vi, du, swirl = self.c.wake(3000, 460, 1.93, 1.225, 0)
    area = math.pi*(1.93/2)**2
    self.assertAlmostEqual(2*1.225*area*vi*vi, 3000)
    self.assertGreater(du, 0)
    self.assertGreater(swirl, 0)
    static, dr = self.wash()
    self.assertGreater(static.fy, 0)
    self.assertGreater(static.roll, 0)
    self.assertLess(static.yaw, 0)
    self.assertGreater(dr.fy, 0)
    self.assertLess(dr.yaw, 0) # positive physical dr is left pedal
    nose_up, _ = self.wash(de=-0.1)
    self.assertGreater(nose_up.pitch, 0)
    # More rapid forward inflow gives weaker swirl velocity at fixed load.
    self.assertLess(self.c.wake(3000, 460, 1.93, 1.225, 65)[2], swirl)
    for load in self.wash(thrust=-100, torque=-15, u=35, w=5, de=.2):
      self.assertTrue(all(x == 0 for x in vars(load).values()))

  def test_tail_rate_damping(self):
    base, _ = self.wash(u=30)
    pitching, _ = self.wash(u=30, q=0.1)
    yawing, _ = self.wash(u=30, r=0.1)
    self.assertLess(pitching.pitch, base.pitch)
    self.assertLess(yawing.yaw, base.yaw)

  def test_roll_angular_momentum_balance(self):
    e = PistonEngine(.025)
    e.rpm = 1200
    for mixture in (1, 0):
      for _ in range(400):
        old_rpm = e.rpm
        _, torque, _ = e.prop.update(old_rpm, 35, 1.225)
        e.update(35, 1.0, mixture, False, 1.225, 0, 100)
        rotor_change = e.moi*(e.rpm-old_rpm)*2*math.pi/60
        self.assertAlmostEqual(e.roll_reaction*e.delta_t+rotor_change,
                               -torque*e.delta_t, places=9)
      if mixture:
        self.assertLess(e.roll_reaction, 0)
      else:
        self.assertGreater(e.roll_reaction, 0)


if __name__ == '__main__':
  unittest.main()
