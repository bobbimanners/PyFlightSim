#!/usr/bin/python3

import propeller
import convert
import math

# Simple normally-aspirated Lycoming IO-360-L2A model (C172S).
# Rated power is NET shaft power, not indicated power before friction.
class PistonEngine:
  moi          = 1.5     # Effective engine + prop rotational inertia, kg m^2
  rho_0        = 1.225   # kg/m^3
  max_power_sl = 134.2e3 # 180 bhp at 2700 RPM
  max_rpm      = 2700    # Rated speed; not an artificial RPM governor
  min_rpm      = 550
  idle_rpm     = 600
  full_rich    = 11.5    # Approximate sea-level air/fuel mass ratio
  mix_max_p    = 12.5
  mix_best_ec  = 16.0
  mix_peak_egt = 15.0
  idle_throt   = 0.095   # Empirically calibrated for ~600 RPM static idle
  bsfc_rich    = 0.29    # kg per kWh at rated, full-rich power

  def __init__(self, delta_t):
    self.delta_t = delta_t
    self.prop = propeller.FixedPitchProp()
    self.rpm = 0.0
    self.egt = 0.0
    self.fuel_flow = 0.0
    self.running = False
    self.brake_power = 0.0 # Net engine shaft power (W), signed
    self.shaft_power = 0.0 # Aerodynamic propeller shaft power (W), signed
    self.prop_torque = 0.0 # Aerodynamic propeller load (Nm), signed
    self.roll_reaction = 0.0 # Mean reaction on airframe over last step (Nm)

  def mixture_power(self, afr):
    # Normalized for the published full-rich takeoff rating.
    # A modest gain at best-power mixture, falling away rich and lean.
    if afr <= self.mix_max_p:
      factor = 1.0 - 0.04*(self.mix_max_p-afr)
    elif afr <= self.mix_best_ec:
      factor = 1.0 - 0.075*(afr-self.mix_max_p)/(self.mix_best_ec-self.mix_max_p)
    else:
      factor = 0.925 - 0.20*(afr-self.mix_best_ec)
    return max(0.0, factor)/(1.0-0.04*(self.mix_max_p-self.full_rich))

  def friction(self, rpm):
    # Effective friction and pumping/compression losses (Nm).
    return 8.0 + 0.008*rpm

  def net_full_torque(self, rpm, density_ratio, mixture_factor):
    # Broad, nearly flat torque curve; smoothly reduced at low RPM.
    # No detailed manifold pressure, volumetric efficiency or motor map.
    curve = min(1.03, 0.90 + 0.10*rpm/self.max_rpm)
    rated_torque = self.max_power_sl/convert.rpmtoradpersecond(self.max_rpm)
    return rated_torque*curve*density_ratio*mixture_factor

  # axial_speed in m/s, rho in kg/m^3, fuellev in litres.
  # altitude retained for compatibility; available power uses density.
  # Returns RPM, thrust (N), mean fuel flow for this step (lb/hr), EGT (F).
  def update(self, axial_speed, throttle, mixture, starter, rho, altitude, fuellev):
    throttle = self.idle_throt + (1-self.idle_throt)*max(0.0, min(1.0, throttle))
    mixture = max(0.0, min(1.0, mixture))
    density_ratio = max(0.0, rho/self.rho_0)
    # Mixture meters fuel, not AFR directly. At altitude a given
    # setting becomes richer as air density falls.
    afr = self.full_rich*density_ratio/max(mixture, 1e-9)
    mix_factor = self.mixture_power(afr)
    can_fire = mixture > 0.01 and fuellev > 0 and mix_factor > 0 and afr >= 5.0
    if starter and can_fire:
      # Retain simplified starter (no separate battery/starter model).
      self.rpm = max(self.rpm, 1000.0)

    # Integrate crankshaft/prop inertia with a bounded substep.
    # Combustion can resume if a windmilling engine has sufficient RPM.
    steps = max(1, math.ceil(self.delta_t/0.025))
    dt = self.delta_t/steps
    flow_sum = 0.0
    reaction_sum = 0.0
    for i in range(steps):
      self.running = can_fire and self.rpm >= self.min_rpm
      friction = self.friction(self.rpm)
      combustion = 0.0
      fuel_kg_h = 0.0
      if self.running:
        net_full = self.net_full_torque(self.rpm, density_ratio, mix_factor)
        # Add friction to the rated net torque before applying throttle.
        combustion = throttle*(net_full + friction)
        # Airflow is approximately proportional to RPM, throttle and
        # density. Mixture sets the fuel/air ratio; calibration is BSFC.
        fuel_kg_h = self.max_power_sl/1000*self.bsfc_rich * (
            self.rpm/self.max_rpm)*throttle*mixture
        fuel_kg_h = max(fuel_kg_h, 1.5*mixture*density_ratio)

      thrust, prop_torque, self.shaft_power = self.prop.update(self.rpm, axial_speed, rho)
      net_torque = combustion-friction
      self.brake_power = net_torque*convert.rpmtoradpersecond(self.rpm)
      ang_acc = (net_torque-prop_torque)/self.moi
      old_rpm = self.rpm
      self.rpm = max(0.0, self.rpm + convert.radpersecondtorpm(ang_acc)*dt)
      # External aerodynamic torque acts on the rotor; the airframe
      # receives the remainder after the rotor angular momentum changes.
      # Use actual delta RPM, including the stop constraint. The artificial
      # starter RPM jump above deliberately does not impart an impulse.
      reaction_sum -= prop_torque + self.moi*convert.rpmtoradpersecond(
          self.rpm-old_rpm)/dt
      flow_sum += fuel_kg_h/0.45359237

      if self.running:
        tgt_egt = 1200 + (afr-self.mix_peak_egt)*(20 if afr < self.mix_peak_egt else -10)
      else:
        tgt_egt = 0.0
      self.egt += (tgt_egt-self.egt)*(-math.expm1(-dt/10.0))

    # Return force at the updated speed; shaft power for diagnostics.
    thrust, self.prop_torque, self.shaft_power = self.prop.update(self.rpm, axial_speed, rho)
    self.roll_reaction = reaction_sum/steps
    self.fuel_flow = flow_sum/steps
    return (self.rpm, thrust, self.fuel_flow, self.egt)
