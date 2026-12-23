#!/usr/bin/python3
"""Three independent spring/damper wheel contacts on a level runway.

Vectors are forward/right/up, or north/east/up. Moment and rate components
are conventional aircraft roll (right down), pitch (nose up), yaw (right).
All dimensions and forces are SI.
"""
import math
from dataclasses import dataclass


def dot(a, b):
  return sum(x*y for x, y in zip(a, b))


def add(a, b):
  return tuple(x+y for x, y in zip(a, b))


def scale(a, s):
  return tuple(x*s for x in a)


def transform(m, v):
  return tuple(dot(row, v) for row in m)


def transpose(m, v):
  return tuple(sum(m[j][i]*v[j] for j in range(3)) for i in range(3))


def moment(r, f):
  # Convert algebraic cross product in x-forward/y-right/z-up axes
  # to conventional aircraft moment signs.
  x, y, z = r
  fx, fy, fz = f
  return (z*fy-y*fz, x*fz-z*fx, x*fy-y*fx)


@dataclass(frozen=True)
class Wheel:
  name: str
  foot: tuple       # unloaded tyre contact position relative to CG
  spring: float    # N/m
  damper: float    # Ns/m
  travel: float    # allowable compression, m
  max_load: float  # estimated structural limit, N
  steered: bool = False
  braked: bool = True


@dataclass
class Contact:
  wheel: Wheel
  compression: float
  normal: float
  point: tuple
  forward: tuple
  lateral: tuple
  jlong: float = 0.0 # longitudinal tyre impulse (Ns)
  jlat: float = 0.0  # lateral tyre impulse (Ns)


@dataclass
class GearLoads:
  force: tuple
  moments: tuple
  contacts: list
  crash: str = ''


class LandingGear:
  # Wheelbase and track from References/Cessna172-FlightSimulationData.pdf.
  # CG, strut length, stiffness, damping and limits are engineering estimates.
  wheelbase = 1.63
  track = 2.53
  main_x = -0.38
  nose_x = main_x + wheelbase
  reference_mass = 950.0
  rest_cg_height = 1.05
  main_k = 40000.0
  nose_k = 30000.0
  nose_fraction = -main_x/wheelbase
  main_compression = reference_mass*9.81*(1-nose_fraction)/(2*main_k)
  nose_compression = reference_mass*9.81*nose_fraction/nose_k
  wheels = (
    Wheel('left', (main_x, -track/2, -rest_cg_height-main_compression),
          main_k, 4500.0, 0.32, 25000.0),
    Wheel('right', (main_x, track/2, -rest_cg_height-main_compression),
          main_k, 4500.0, 0.32, 25000.0),
    Wheel('nose', (nose_x, 0.0, -rest_cg_height-nose_compression),
          nose_k, 3500.0, 0.30, 16000.0, True, False),
  )
  # Approximate extremities for collision detection (not render geometry).
  strike_points = (
    ('propeller', (2.0, 0.0, -0.78)),
    ('tail', (-4.0, 0.0, 0.10)),
    ('left wingtip', (0.0, -5.5, 0.65)),
    ('right wingtip', (0.0, 5.5, 0.65)),
    ('belly', (0.0, 0.0, -0.60)),
  )
  steer_limit = math.radians(10.0)
  rolling_coefficient = 0.015
  tyre_mu = 0.75
  cornering_slope = 4.0 # lateral force / normal force / slip angle
  iterations = 8

  def initial_height(self, mass):
    # Close to static equilibrium for the chosen mass. The springs settle
    # the small residual pitch error if the mass differs from reference.
    return self.rest_cg_height + (self.reference_mass-mass)*9.81/(
        2*self.main_k+self.nose_k)

  def evaluate(self, height, attitude, velocity, rates, mass, inertia,
               accel, angular_accel, dt, rudder, brakes):
    """Return body forces/moments. accel/angular_accel exclude the wheels.

    Normal loads are compliant; horizontal tyre impulses solve the point
    velocity constraints using the full translational/rotational mass.
    brakes is (left_brake, right_brake), each boolean.
    """
    force = (0.0, 0.0, 0.0)
    moments = (0.0, 0.0, 0.0)
    contacts = []
    crash = ''
    up = transpose(attitude, (0.0, 0.0, 1.0))

    for name, point in self.strike_points:
      if height+transform(attitude, point)[2] < -0.02:
        crash = name+' strike'
        break

    for wheel in self.wheels:
      rx, ry, rz = transform(attitude, wheel.foot)
      compression = -(height+rz)
      if compression <= 0:
        continue
      if compression > wheel.travel and not crash:
        crash = wheel.name+' suspension bottomed out'
      normal_speed = dot(velocity, up)+dot(rates, moment(wheel.foot, up))
      normal = max(0.0, wheel.spring*compression-wheel.damper*normal_speed)
      if normal > wheel.max_load and not crash:
        crash = wheel.name+" gear overloaded"
      # Apply loads at the actual runway contact, not the unloaded foot.
      point = transpose(attitude, (rx, ry, -height))
      steer = self.steer_limit*max(-1.0, min(1.0, rudder)) if wheel.steered else 0.0
      fx, fy, _ = transform(attitude, (math.cos(steer), math.sin(steer), 0))
      length = math.hypot(fx, fy)
      if length < 1e-9:
        continue
      forward = transpose(attitude, (fx/length, fy/length, 0.0))
      lateral = transpose(attitude, (-fy/length, fx/length, 0.0))
      contact = Contact(wheel, compression, normal, point, forward, lateral)
      contacts.append(contact)
      f = scale(up, normal)
      force = add(force, f)
      moments = add(moments, moment(point, f))

    # Predict end-of-step velocities before tangential tyre forces.
    v = add(velocity, scale(add(accel, scale(force, 1/mass)), dt))
    omega = add(rates, scale(add(angular_accel,
                tuple(m/i for m, i in zip(moments, inertia))), dt))

    def apply_impulse(axis, arm, impulse):
      nonlocal v, omega
      v = add(v, scale(axis, impulse/mass))
      omega = add(omega, tuple(impulse*a/i for a, i in zip(arm, inertia)))

    # Sequential projected impulses: static friction at low speed,
    # speed-dependent cornering stiffness, and a common friction circle.
    # Brakes act on the mains only. Unbraked wheels can roll freely,
    # opposed by small rolling resistance. No independent wheel spin state.
    for _ in range(self.iterations):
      for c in contacts:
        if c.normal <= 0:
          continue
        xarm, yarm = moment(c.point, c.forward), moment(c.point, c.lateral)
        invx = 1/mass+sum(a*a/i for a, i in zip(xarm, inertia))
        invy = 1/mass+sum(a*a/i for a, i in zip(yarm, inertia))
        vx = dot(v, c.forward)+dot(omega, xarm)
        jx = c.jlong-vx/invx
        cap = self.tyre_mu*c.normal*dt
        braked = c.wheel.braked and brakes[0 if c.wheel.name == 'left' else 1]
        xcap = cap if braked else self.rolling_coefficient*c.normal*dt
        jx = max(-xcap, min(xcap, jx))
        apply_impulse(c.forward, xarm, jx-c.jlong)
        c.jlong = jx

        vy = dot(v, c.lateral)+dot(omega, yarm)
        soft = abs(vx)/(self.cornering_slope*c.normal*dt)
        jy = c.jlat-(vy+soft*c.jlat)/(invy+soft)
        ycap = math.sqrt(max(0.0, cap*cap-jx*jx))
        jy = max(-ycap, min(ycap, jy))
        apply_impulse(c.lateral, yarm, jy-c.jlat)
        c.jlat = jy

    for c in contacts:
      f = add(scale(c.forward, c.jlong/dt), scale(c.lateral, c.jlat/dt))
      force = add(force, f)
      moments = add(moments, moment(c.point, f))

    return GearLoads(force, moments, contacts, crash)
