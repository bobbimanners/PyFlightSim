# PyFlightSim
Simple flight simulator written in Python 3 / Pygame.

![Ready for takeoff!](https://github.com/bobbimanners/PyFlightSim/blob/main/screenshot.png?raw=true)

# What is PyFlightSim

PyFlightSim is a simple flight simulator written in Python as a prototype for a future 8-bit implementation.  It is based on the Cessna 172 and tries to use real specifications where I could find them.  Check the "References" folder if you are interested in some of the real-world data I used to develop the flight model.

It is a true simulation based on Newton's second law of motion.  The coefficient of lift, coefficient of drag and moment of lift data for the Cessna 172 were obtained from [this paper](https://github.com/bobbimanners/PyFlightSim/blob/main/References/Cessna172-FlightSimulationData.pdf), which is based on a computational fluid dynamics (CFD) simulation.

The 3D engine is implemented from scratch without the use of OpenGL and supports wireframe graphics with shaded polygons.  The shaded polygons are used for the display of the runway, the centreline stripes and also any lakes or other coloured regions of the ground.

The code is intentionally as simple as possible with a view to being implemented on a much smaller computer in future (such as 8 bit or 16 bit architectures.)  It may also be useful to those trying to understand the physics of flight simulation or techniques for projecting wireframe graphics.

# Prerequisites

- Python 3
- Pygame library
- SDL2 (used by Pygame)

# Key Mapping

PyFlightSim can be controlled entirely using the keyboard.  If a joystick is plugged in, then it can be used to control the elevators, ailerons and throttle.  If a joystick is detected it is enabled by default and can be disabled using the `Ctrl-J` command.

## Control Surfaces

The keys for the control surfaces (elevator, ailerons, rudder, flaps and trim) are the same as those from the venerable Sublogic Flight Simulator 2 for the Apple II.  It is based on these adjacent keys:
```
   R  T  Y
   F  G  H
C  V  B  N  M
```
The 'stick' is controlled by:
```
      T
   F  G  H
      B
```
So `T` is elevator down while `B` is elevator up.  `F` and `H` move the ailerons to bank left and right, and `G` centres the ailerons.  `Ctrl-G` centres the keyboard elevator input without changing trim.

To the right of this cluster, `Y` is flaps up one notch and `N` is flaps down one notch.

To the left, `R` trims nose down and `V` trims nose up in 0.25-degree increments. Trim shifts the elevator neutral position by up to 10 degrees in either direction without reducing its full travel. The current setting appears below the stick display.

Finally `C` and `M` are rudder left and right respectively.

## Engine Controls

The throttle is controlled by the `-` and `=` keys on the main keypad.

The mixture is adjusted using the `[` and `]` keys immediately below.

`S` will fire the starter motor and attempt to start the engine.

## Propeller / Airframe Coupling

The clockwise propeller produces a left rolling reaction, asymmetric
thrust (P-factor), gyroscopic pitch/yaw moments and a rotating slipstream
at the tail. The extra tail airflow increases elevator and rudder
effectiveness, including at low forward speed. Autorudder includes these
additional forces and moments when finding its rudder setting.

The wake geometry, immersed tail areas and P-factor sensitivity in
`prop_coupling.py` are adjustable engineering estimates, not measured C172
data. The model does not yet include wing propwash, fixed rigging offsets,
reverse-flow or windmilling wake aerodynamics, or differential tire loads.

Run the headless powerplant and coupling regression checks with:

```
python3 -m unittest -v test_powerplant test_prop_coupling
```

## Brakes

`P` toggles the parking brake.  Holding down `SPACE` will engage both main-wheel brakes. Hold `,` for the left brake or `.` for the right brake (differential braking).

## Landing gear and ground handling

Three separate spring/damper contacts act on the rigid body, with
steerable nose wheel, rolling resistance, load-dependent tyre friction
and independently braked main wheels. The contact forces act at the
runway and create pitch, roll and yaw moments; there are no artificial
velocity constraints or forced ground attitude. Gear compression and
load limits, plus approximate propeller, wingtip, tail and belly
clearance points, determine crashes.

`z_world` now means the CG height above the runway datum, including when
parked; the camera has an approximate eye-height offset above the CG.
`landing_gear.py` contains the estimated suspension/tyre constants.
Wheelbase and track come from the bundled C172 reference. The runway is
still flat, with no wheel rotational state or anti-skid.

Headless regression tests (including scripted takeoff and touchdown):

```
python3 -m unittest -v
```

## Ground effect

Wing height above the runway (including pitch and bank) continuously
modifies the static lift/drag coefficients. The induced-drag factor
follows an empirical fit to the FAA handbook's constant-lift ground
effect figures. Only the induced component of the existing drag polar
is corrected; profile drag is unchanged. A finite-wing lift-slope
correction increases lift at a given angle of attack, reduced downwash
changes the tail lift and pitching moment, and unequal left/right
wing height contributes roll and yaw moments.

The wing height and tail downwash sensitivity are estimates; the effect
fades out at large angles of attack, sideslip or bank. It does not
modify propeller aerodynamics or simulate unsteady wake/ground interaction.
Set `Airplane.ground_effect_enabled = False` in `flight` for an A/B
comparison. The console prints the wing height, induced-drag factor
and coefficient increments.

## Other

`Ctrl-Z` toggles the "auto-rudder" function.  This is on by default when airborne.  The auto-rudder feature will apply as much rudder as necessary to maintain a balanced turn.  You can disable it in order to perform sideslips and other aerobatic manoevers (such as aileron rolls.)

Autorudder turns off when on the ground, so you can steer using the rudder (`C` and `M`).

`Ctrl-J` enables or disables the joystick, if one was detected.  `Alt-J` will record the current joystick position as the centre (allowing joysticks to be calibrated.)

## View Controls

You can look all around you using the numeric keypad:
```
7 8 9
4   6
1 2 3
```
The `8` key will return you to the normal forwards looking view.

# Quick Take-off

- Press `S` to fire the starter.  Idle is around 600RPM.
- Disengage the parking brake with `P`.
- Advance the throttle to max by holding down `=` until the throttle is at the top (black circle).
- Plane will begin rolling forwards.
- Once you have around 60kts, smoothly pull back on the stick by hitting `B` a few times.  The nose should rise and the aircraft will be begin to climb.
- Establish an approximate 65kt climb (around 7 degrees nose up, 2700 RPM).
- Enjoy!

