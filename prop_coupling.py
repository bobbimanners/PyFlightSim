#!/usr/bin/python3
"""Approximate propeller/airframe coupling for a clockwise C172 propeller.

Body force components: right and up. Moments use conventional aircraft
signs: right wing down, nose up, nose right. SI units throughout.
"""
import math
from dataclasses import dataclass


@dataclass
class Loads:
  fy: float = 0.0
  fz: float = 0.0
  roll: float = 0.0
  pitch: float = 0.0
  yaw: float = 0.0


class PropCoupling:
  # Estimates, not measured C172 geometry or slipstream survey data.
  p_factor_gain = 1.5     # thrust centroid sensitivity to oblique inflow
  tail_arm = 4.0          # effective distance behind CG (m)
  fin_height = 0.5        # effective fin force application above CG (m)
  wake_velocity_fraction = 0.65 # fraction of ideal far-wake speed increment
  swirl_fraction = 0.35   # fraction of ideal mean swirl arriving at fin
  horizontal_wash_area = 0.7 # effective immersed horizontal tail area (m^2)
  vertical_wash_area = 0.4   # effective immersed vertical tail area (m^2)
  tail_lift_slope = 3.0      # per radian, finite aspect ratio
  control_wash_fraction = 0.6 # portion of control effectiveness in wake

  def p_factor(self, thrust, rpm, diameter, u, v, w):
    # w is aircraft velocity DOWN (not the simulator's z-up component).
    # Clockwise prop: right blade moves down, top blade moves right.
    # Oblique inflow shifts positive thrust toward the faster-moving blade.
    # Scale with transverse velocity / representative blade speed, not
    # pitch attitude. Bound the offset to 25% radius at extreme inflow.
    if thrust <= 0 or rpm <= 0 or u < 0:
      return (0.0, 0.0)
    radius = diameter/2
    blade_speed = 0.7*radius*rpm*2*math.pi/60
    denominator = math.hypot(blade_speed, u)
    dy = self.p_factor_gain*radius*w/denominator
    dz = -self.p_factor_gain*radius*v/denominator # down-positive
    offset = math.hypot(dy, dz)
    if offset > 0.25*radius:
      dy *= 0.25*radius/offset
      dz *= 0.25*radius/offset
    # r x F in forward/right/down axes with axial thrust.
    return (dz*thrust, -dy*thrust) # pitch, yaw

  @staticmethod
  def gyro_moments(angular_momentum, pitch_rate, yaw_rate):
    # Reaction on airframe = -omega_body x H_rotor (FRD axes).
    return (-angular_momentum*yaw_rate, angular_momentum*pitch_rate)

  def wake(self, thrust, prop_torque, diameter, rho, u):
    # Ideal actuator disk momentum: T = 2*rho*A*vi*(u+vi).
    # Wake is only modelled in forward, positive-thrust conditions.
    if thrust <= 0 or rho <= 0 or u < 0:
      return (0.0, 0.0, 0.0)
    radius = diameter/2
    area = math.pi*radius**2
    vi = (thrust/(rho*area))/(math.sqrt(u*u+2*thrust/(rho*area))+u)
    du = 2*self.wake_velocity_fraction*vi
    # Q = mass flow * representative radius * tangential wake velocity.
    mdot = rho*area*(u+vi)
    swirl = self.swirl_fraction*prop_torque/(mdot*0.7*radius)
    swirl = max(-0.5*(u+du), min(0.5*(u+du), swirl))
    return (vi, du, swirl)

  def tail_wash(self, thrust, prop_torque, diameter, rho, u, v, w,
                q_rate, r_rate, de, wing_area, mac, span,
                CL_de, Cm_de, CY_dr, Cl_dr, Cn_dr):
    # Return ADDITIONAL loads only, plus additional loads per radian of
    # rudder. Existing free-stream derivatives remain unchanged.
    vi, du, swirl = self.wake(thrust, prop_torque, diameter, rho, u)
    dq = 0.5*rho*du*(2*u+du)
    # Small-angle local tail force increments: q*alpha ~ rho*U*w/2.
    # At the tail, pitch-up adds downward velocity; yaw-right adds
    # leftward velocity. Tail lift and side force oppose these motions.
    w_tail = w + self.tail_arm*q_rate
    v_tail = v - self.tail_arm*r_rate
    # Bound the linear tail approximation outside normal flight.
    bound = 0.5*max(u+du, 0.0)
    w_tail = max(-bound, min(bound, w_tail))
    v_tail = max(-bound, min(bound, v_tail))
    fz = 0.5*rho*self.horizontal_wash_area*self.tail_lift_slope*du*w_tail
    # Clockwise slipstream pushes the upper fin toward the right.
    fy = 0.5*rho*self.vertical_wash_area*self.tail_lift_slope*(
        (u+du)*swirl - du*v_tail)
    extra_qS = dq*wing_area*self.control_wash_fraction
    base = Loads(fy=fy, fz=fz + extra_qS*CL_de*de,
                 roll=self.fin_height*fy,
                 pitch=-self.tail_arm*fz + extra_qS*mac*Cm_de*de,
                 yaw=-self.tail_arm*fy)
    rudder = Loads(fy=extra_qS*CY_dr,
                   roll=extra_qS*span*Cl_dr,
                   yaw=extra_qS*span*Cn_dr)
    return (base, rudder)
