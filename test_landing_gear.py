#!/usr/bin/python3
"""Headless wheel contacts and integrated ground/air transitions."""
import ast
import contextlib
import io
import math
from pathlib import Path
import unittest

import convert
import engine
import landing_gear
import ground_effect
import prop_coupling
import wing_tables


class GearTests(unittest.TestCase):
  def setUp(self):
    self.gear = landing_gear.LandingGear()
    self.mass = self.gear.reference_mass
    self.inertia = (2424.2, 2427.3, 4372.5)
    self.identity = ((1, 0, 0), (0, 1, 0), (0, 0, 1))

  def loads(self, v=(0, 0, 0), rates=(0, 0, 0), height=None,
            attitude=None, accel=(0, 0, -9.81), rudder=0, brakes=(False, False)):
    return self.gear.evaluate(
        self.gear.rest_cg_height if height is None else height,
        self.identity if attitude is None else attitude, v, rates,
        self.mass, self.inertia, accel, (0, 0, 0), .025, rudder, brakes)

  def test_static_equilibrium(self):
    load = self.loads()
    self.assertAlmostEqual(load.force[2], self.mass*9.81)
    self.assertAlmostEqual(load.moments[0], 0)
    self.assertAlmostEqual(load.moments[1], 0)
    self.assertAlmostEqual(load.contacts[0].normal, load.contacts[1].normal)
    self.assertAlmostEqual(load.contacts[2].normal/(self.mass*9.81),
                           self.gear.nose_fraction)

  def test_no_airborne_or_tensile_contact(self):
    load = self.loads(height=10)
    self.assertEqual(load.contacts, [])
    self.assertEqual(load.force, (0, 0, 0))
    load = self.loads(v=(0, 0, 10))
    self.assertTrue(all(c.normal == 0 for c in load.contacts))

  def test_roll_load_transfer_and_restoring_moment(self):
    phi = .03
    attitude = ((1, 0, 0), (0, math.cos(phi), math.sin(phi)),
                (0, -math.sin(phi), math.cos(phi)))
    load = self.loads(attitude=attitude)
    self.assertGreater(load.contacts[1].normal, load.contacts[0].normal)
    self.assertLess(load.moments[0], 0)

  def test_brakes_and_friction_circle(self):
    parked = self.loads(accel=(3, 0, -9.81), brakes=(True, True))
    self.assertLess(parked.force[0], -0.5*3*self.mass) # pitch is free to respond
    coasting = self.loads(v=(15, 0, 0))
    braked = self.loads(v=(15, 0, 0), brakes=(True, True))
    self.assertLess(braked.force[0], 10*coasting.force[0])
    self.assertLess(braked.moments[1], 0) # braking pitches nose down
    left = self.loads(v=(15, 0, 0), brakes=(True, False))
    right = self.loads(v=(15, 0, 0), brakes=(False, True))
    self.assertLess(left.moments[2], 0)
    self.assertGreater(right.moments[2], 0)
    skid = self.loads(v=(15, 10, 0), brakes=(True, True))
    for c in skid.contacts:
      self.assertLessEqual(math.hypot(c.jlong, c.jlat),
                           self.gear.tyre_mu*c.normal*.025+1e-9)
    self.assertLess(skid.force[1], 0)

  def test_steering_and_crash_checks(self):
    right = self.loads(v=(8, 0, 0), rudder=1)
    left = self.loads(v=(8, 0, 0), rudder=-1)
    self.assertGreater(right.moments[2], 0)
    self.assertLess(left.moments[2], 0)
    self.assertTrue(self.loads(height=.5).crash)
    self.assertTrue(self.loads(v=(0, 0, -8)).crash)


class AirframeGearTests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    # flight is an executable script; load just its class without starting
    # pygame, the joystick, or the display. Exercise the actual physics.
    path = Path(__file__).with_name('flight')
    tree = ast.parse(path.read_text())
    airplane = next(n for n in tree.body if isinstance(n, ast.ClassDef)
                    and n.name == 'Airplane')
    ns = dict(math=math, convert=convert, engine=engine, wing_tables=wing_tables,
              prop_coupling=prop_coupling, landing_gear=landing_gear,
              ground_effect=ground_effect)
    exec(compile(ast.Module(body=[airplane], type_ignores=[]), str(path), 'exec'), ns)
    cls.Airplane = ns['Airplane']

  def plane(self):
    a = self.Airplane.__new__(self.Airplane)
    a.engine = engine.PistonEngine(a.delta_t)
    a.fuel_left = a.fuel_right = a.init_tank_fill*a.fuel_capacity/2
    a.mass = a.empty_mass+a.pax_mass+(a.fuel_left+a.fuel_right)*a.fuel_density
    a.z_world = a.gear.initial_height(a.mass)
    a.hdg = 0
    a.autorudder = False
    return a

  @staticmethod
  def step(a):
    with contextlib.redirect_stdout(io.StringIO()):
      a.update_engine()
      a.update()

  def test_parked_full_power(self):
    a = self.plane()
    a.throttle = 1
    a.starter = True
    for _ in range(400):
      self.step(a)
    self.assertTrue(a.ground_mode == a.mode_fullgnd)
    self.assertLess(math.hypot(a.x_d, a.y_d), .02)
    self.assertLess(math.hypot(a.n_world-3000, a.e_world), .3)
    self.assertLess(a.pitch, 0)

  def test_touchdown_main_gear_first(self):
    a = self.plane()
    a.z_world = 1.9
    a.pitch = math.radians(5)
    a.x_d, a.y_d, a.z_d = a.transpose_vec(a.body_to_world_matrix(), (25, 0, -1.5))
    a.pbrake = False
    a.ground_mode = a.mode_air
    first = None
    for _ in range(160):
      self.step(a)
      names = {c.wheel.name for c in a.gear_loads.contacts if c.normal > 0}
      if names and first is None:
        first = names
    self.assertEqual(first, {'left', 'right'})
    self.assertEqual(a.ground_mode, a.mode_fullgnd)
    self.assertLess(abs(a.z_d_world), .1)
    self.assertGreater(a.x_d, 15)

  def test_ground_effect_before_wheel_contact(self):
    # Same airborne attitude, speed and engine state, with and without
    # ground effect. The enabled model must increase vertical velocity
    # before a tyre touches the runway, without an artificial force at V=0.
    results = []
    for enabled in (False, True):
      a = self.plane()
      a.ground_effect_enabled = enabled
      a.z_world = 2.0
      a.pitch = math.radians(7)
      a.ground_mode = a.mode_air
      a.x_d, a.y_d, a.z_d = a.transpose_vec(a.body_to_world_matrix(), (30, 0, 0))
      self.step(a)
      self.assertFalse(a.gear_loads.contacts)
      results.append(a.z_d_world)
    self.assertGreater(results[1], results[0])
    stationary = []
    for enabled in (False, True):
      a = self.plane()
      a.ground_effect_enabled = enabled
      a.z_world = 2.0
      a.ground_mode = a.mode_air
      self.step(a)
      stationary.append((a.x_d, a.y_d, a.z_d, a.pitch_d))
    self.assertEqual(stationary[0], stationary[1])

  def test_takeoff_with_scripted_controls(self):
    a = self.plane()
    a.throttle = 1
    a.starter = True
    a.pbrake = False
    a.autorudder = True
    mains_only = False
    for _ in range(960):
      hdg = math.atan2(math.sin(a.hdg), math.cos(a.hdg))
      if a.ground_mode != a.mode_air or a.z_world < 10:
        a.rudder = max(-1, min(1, -1.5*hdg-1.5*a.yaw_d+.06))
      a.aileron = max(-1, min(1, -2*a.roll-.7*a.roll_d+.025))
      target = math.radians(8) if a.ias > 26 else 0
      a.elevator = max(-.6, min(.6, 2.4*(target-a.pitch)-.8*a.pitch_d))
      self.step(a)
      mains_only |= a.ground_mode == a.mode_maingnd
    self.assertTrue(mains_only)
    self.assertEqual(a.ground_mode, a.mode_air)
    self.assertGreater(a.z_world, 10)
    self.assertGreater(a.z_d_world, 0)


if __name__ == '__main__':
  unittest.main()
