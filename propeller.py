#!/usr/bin/python3

import math

# Fixed-pitch propeller, using the conventional advance-ratio coefficients:
# J = V/(n*D), T = CT*rho*n^2*D^4, P = CP*rho*n^3*D^5.
# Q = P/(2*pi*n). Positive Q is a load on the engine.
class FixedPitchProp:
  diameter = 1.93 # McCauley 76-inch propeller, metres

  # Approximate performance map, calibrated to C172S static RPM,
  # climb and cruise performance. NOT measured McCauley propeller data.
  # Includes the transition to negative thrust and windmilling torque.
  #       J      CT      CP
  coeffs = (
    (0.00,  0.120,  0.058),
    (0.20,  0.108,  0.057),
    (0.40,  0.083,  0.053),
    (0.50,  0.071,  0.051),
    (0.60,  0.061,  0.049),
    (0.75,  0.046,  0.045),
    (0.90,  0.018,  0.027),
    (1.00,  0.000,  0.014),
    (1.10, -0.018,  0.000),
    (1.25, -0.040, -0.012),
    (1.50, -0.075, -0.035),
  )

  def calc_coefficients(self, advance_ratio):
    # Return CT and CQ (CQ = CP/(2*pi)), not CT and CP.
    # Small backwards motion uses static coefficients; reverse flight
    # and reverse propeller rotation are outside this model.
    j = max(0.0, advance_ratio)
    for (j0, ct0, cp0), (j1, ct1, cp1) in zip(self.coeffs, self.coeffs[1:]):
      if j <= j1:
        f = (j-j0)/(j1-j0)
        return (ct0 + f*(ct1-ct0), (cp0 + f*(cp1-cp0))/(2*math.pi))
    j0, ct0, cp0 = self.coeffs[-1]
    # At large J, scale with V^2 rather than RPM^2.
    scale = (j/j0)**2
    return (ct0*scale, cp0*scale/(2*math.pi))

  # Returns thrust (N), torque load (Nm) and shaft power (W).
  # axial_speed is air-relative velocity along the prop shaft (m/s).
  def update(self, rpm, axial_speed, rho):
    n = max(0.0, rpm)/60.0
    d = self.diameter
    jmax, ctmax, cpmax = self.coeffs[-1]
    if axial_speed > jmax*n*d:
      # Evaluate the large-J limit directly, including at zero RPM.
      # A stopped prop has drag and an aerodynamic starting torque.
      scale = max(0.0, rho)*(axial_speed/jmax)**2
      thrust = ctmax*scale*d**2
      torque = cpmax*scale*d**3/(2*math.pi)
    else:
      j = max(0.0, axial_speed)/(n*d) if n > 0 else 0.0
      ct, cq = self.calc_coefficients(j)
      thrust = ct*max(0.0, rho)*n**2*d**4
      torque = cq*max(0.0, rho)*n**2*d**5
    return (thrust, torque, torque*2*math.pi*n)
