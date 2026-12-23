#!/usr/bin/python3
"""Low-order lifting-wing ground effect for a flat runway, SI units."""
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class GroundEffect:
  wing_height: float
  induced_factor: float    # ratio at constant lift; not total drag ratio
  dcl: float = 0.0
  dcd: float = 0.0
  dcm: float = 0.0
  droll: float = 0.0
  dyaw: float = 0.0


class GroundEffectModel:
  # High-wing location relative to CG, consistent with Phase 10 wingtip
  # strike geometry. The longitudinal position is approximate.
  wing_z = 0.65
  wing_x = 0.0
  oswald_efficiency = 0.70 # same as the Phase 5 polar in wing.m
  lift_slope = 5.0         # representative finite-wing slope, rad^-1
  tail_area = 2.0          # horizontal tail area, m^2 (bundled C172 data)
  tail_arm = 4.0           # approximate distance behind CG, m
  tail_lift_slope = 3.0    # effective tail lift curve slope, rad^-1
  tail_downwash_gain = 1.3 # estimated ratio of tail/wing downwash changes

  @staticmethod
  def induced_factor(height, span):
    # Smooth empirical fit to FAA PHAK Ch. 5 constant-CL induced-drag
    # reductions (h/b=0.1, 0.25, 1: approximately 48%, 24%, 1.4%).
    # https://www.faa.gov/sites/faa.gov/files/2022-03/pilot_handbook.pdf
    # Limit h/b at very low clearance: the fit is not a near-zero-gap
    # airfoil or inverted-flight model. At high altitude the factor -> 1.
    ratio = max(0.025, height/span)
    return -math.expm1(-4.2*ratio**0.75)

  @staticmethod
  def attached_weight(alpha, beta):
    # Same 10-20 degree alpha blend as the Phase 5 polar. Fade out in
    # large sideslip too, where a spanwise lifting-wing model is invalid.
    def fade(angle, start, end):
      t = max(0., min(1., (abs(math.degrees(angle))-start)/(end-start)))
      return 1-t*t*(3-2*t)
    return fade(alpha, 10, 20)*fade(beta, 15, 35)

  def evaluate(self, height, attitude, span, area, mac, alpha, beta, cl):
    """Return incremental STATIC coefficients; keep the existing tables,
    elevator/rate derivatives and propwash model unchanged.

    height is CG altitude above the runway datum; attitude maps body
    forward/right/up into north/east/up. Each semispan uses a representative
    section at +/- b/4 to approximate the roll effect of unequal clearance.
    """
    up = attitude[2]
    center = height + up[0]*self.wing_x + up[2]*self.wing_z
    arm = span/4
    heights = (center-up[1]*arm, center+up[1]*arm)
    factors = tuple(self.induced_factor(h, span) for h in heights)
    mean_factor = sum(factors)/2
    # Fade when the wing plane is steeply tilted relative to the ground.
    # The two-section approximation is intended for modest bank/pitch.
    upright = max(0., min(1., (up[2]-0.2)/0.3))
    weight = self.attached_weight(alpha, beta)*upright*upright*(3-2*upright)
    if weight == 0:
      return GroundEffect(center, 1.0)

    k = area/(math.pi*self.oswald_efficiency*span**2)
    # With induced angle epsilon ~ k CL, replacing k by phi*k gives
    # CL_ge = CL_oo / [1 - a_oo*k*(1-phi)]. Apply only to the attached
    # static lift, not whole-aircraft control/rate/propwash lift.
    lift_delta = []
    drag_delta = []
    wash_delta = []
    for phi in factors:
      # Fade lift enhancement near stall. The peak remains bounded
      # because a_oo*k < 1, and deep-stall tables are untouched.
      cl_ge = cl/(1-self.lift_slope*k*(1-phi)*weight)
      lift_delta.append(cl_ge-cl)
      # Replace the induced part only: CD0 and other drag are unchanged.
      # Include the new lift squared, rather than reducing drag twice.
      drag_delta.append(weight*k*(phi*cl_ge**2-cl**2))
      wash_delta.append(weight*k*(cl-phi*cl_ge))

    # Reduced downwash increases horizontal-tail effective alpha, hence
    # increases tail lift and produces a nose-down moment for positive CL.
    tail_dcl = (self.tail_area/area*self.tail_lift_slope*self.tail_downwash_gain
                *sum(wash_delta)/2)
    dcm = -self.tail_arm/mac*tail_dcl
    # Differential half-wing forces at +/- b/4. Resolve the incremental
    # lift/drag into body x,z (same wind axes as flight.resolve_aero_forces).
    # A lower right wing generates a left restoring roll for positive CL.
    dl = (lift_delta[0]-lift_delta[1])/2
    dd = (drag_delta[0]-drag_delta[1])/2
    ca, sa, cb = math.cos(alpha), math.sin(alpha), math.cos(beta)
    droll = arm/span*(dl*ca+dd*sa*cb)
    dyaw = arm/span*(dl*sa-dd*ca*cb)
    return GroundEffect(center, mean_factor, sum(lift_delta)/2+tail_dcl,
                        sum(drag_delta)/2, dcm, droll, dyaw)
