# povd_ctl: rotor controller on the Pi

Runs on the Pi Zero 2 W next to the rotor:

- Speed control: ramps the VESC in rpm mode from the web UI. The rotor is never braked: stops, trips and slow-downs are a coast.
- Protection: watches vibration from an MPU-6050 plus the VESC telemetry, and cuts the ramp or the run when something goes wrong.
- Resonance avoidance: backs off a resonance found during a ramp, and crosses listed rpm bands quickly without dwelling in them.
- Balancing: single-plane balancing with a vector method (once-per-rev sensor fitted) or a 4-run method (no sensor).
- Web UI: live plots on port 8080.

```
python3 -m povd_ctl                 # real hardware, config in ./povd.conf
python3 -m povd_ctl --sim           # simulated rotor, VESC, IMU and once-per-rev sensor
python3 -m pytest -q tests          # protocol, analysis and balance maths
```

Copy to the Pi from the Mac (ssh host `rp0-pov-0`):

```
ssh rp0-pov-0 'mkdir -p ~/povd'
scp -r ~/povd/pi ~/povd/tools rp0-pov-0:~/povd/
```

Every setting is a key in `povd.conf`. The same key names are used as labels in the UI, in the CSV log headers and in the websocket messages.

## Wiring

| Pi pin | To |
|---|---|
| GPIO14 TXD (pin 8) | VESC UART RX |
| GPIO15 RXD (pin 10) | VESC UART TX |
| GND (pin 6) | VESC GND (UART connector) |
| 3.3 V (pin 1) | GY-521 (MPU-6050) VCC |
| GPIO2 SDA (pin 3) / GPIO3 SCL (pin 5) | GY-521 SDA / SCL |
| GND (pin 9) | GY-521 GND |
| 5 V (pin 2), GND | A3144 hall sensor VCC, GND (needs 4.5 V minimum; 100 nF across it at the sensor) |
| GPIO4 (pin 7) | A3144 OUT (open collector), 4.7 k pull-up to **3.3 V** (pin 1), never to 5 V; `opr_line = 4`, `opr_edge = falling` |

Pin 1 is the square pad at the SD-card end of the header, inner row; even pins are the outer (board-edge) row.

- The VESC UART is 3.3 V logic. Use no level shifter.
- GY-521: leave XDA, XCL, AD0 and INT open (AD0 open = address 0x68). The on-board regulator accepts 3.3 V or 5 V on VCC; the I2C pull-ups are to 3.3 V either way.
  - Mount it on the bearing or motor plate, not the base.
  - One axis must lie in the rotor plane, perpendicular to the shaft; set that axis in `imu_axis`. `tools/mpu_watch.py` shows which axis moves.
  - Keep its wires short.
- A3144: output goes low when a **south** pole faces the branded (flat, printed) side; a north pole does nothing. GPIO4 is also the default 1-Wire pin, so `dtoverlay=w1-gpio` must not be in config.txt.
- Once-per-rev: the big gear (`beltsolve/55ToothXL.scad`) has five 6 × 3 mm magnet pockets in the rim on its back face.
  - Fit four magnets south pole out, and the index pocket's magnet north pole out. The A3144 ignores the north-out one, so each revolution gives 4 pulses and one double-length gap (confirmed on the bench: 4 of 5 pockets detected).
  - The pulse that ends the gap is the once-per-rev index. `opr_positions = 5` and `opr_missing = 1` tell the software this.
  - A single magnet also works: set `opr_positions = 1` and `opr_missing = 0`.
  - Mount the sensor, branded side toward the gear, facing the back face at the pocket radius (echoed by OpenSCAD), 1–3 mm from it. Twist the three wires together and route them away from the motor phase wires.
  - `opr_pattern_errors` in the UI counts revolutions whose pulse count was wrong. It should stay at 0.

## Pi setup (Raspberry Pi OS bookworm, rp0-pov-0)

```
sudo apt install python3-numpy python3-aiohttp python3-serial python3-smbus2 python3-libgpiod python3-gpiozero i2c-tools
```

`/boot/firmware/config.txt` (above any `[pi4]`-style section header, or under `[all]`):

```
dtparam=i2c_arm=on
dtparam=i2c_arm_baudrate=400000
enable_uart=1
dtoverlay=disable-bt
```

Take the login console off the UART, then reboot:

```
sudo sed -i 's/console=serial0,115200 //' /boot/firmware/cmdline.txt
sudo systemctl disable --now serial-getty@ttyS0 serial-getty@ttyAMA0
sudo systemctl disable hciuart
sudo reboot
```

Check: `ls -l /dev/serial0` points at `ttyAMA0` (not `ttyS0`), `sudo fuser -v /dev/ttyAMA0` prints nothing, `i2cdetect -y 1` shows `68`.

`disable-bt` gives the GPIO header the full UART, and turns off Bluetooth; Wi-Fi is not affected. On the Zero the full UART otherwise belongs to Bluetooth, and `/dev/serial0` is a mini UART whose baud rate moves with the CPU clock. A getty left on the port shows up in pyserial as "device reports readiness to read but returned no data".

Run at boot:

```
sudo cp systemd/povd-ctl.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now povd-ctl
```

- The unit is written for user `rlush` with the repo at `/home/rlush/povd`; edit it if not.
- It starts in idle at every boot and restarts after a crash. The motor does nothing until Run.
- Logs: `journalctl -u povd-ctl -f`.
- The service holds the VESC serial port. Before using `tools/vesc_test.py`: `sudo systemctl stop povd-ctl`; afterwards `sudo systemctl start povd-ctl`.

## Bench scripts (`../tools/`)

Stand-alone checks for each piece of hardware, no `povd_ctl` needed. `scp` them to the Pi's home directory; `rotor_speed.py` imports `vesc_test.py` from the same directory. Results are logged in `BENCH_LOG.md`.

| Script | |
|---|---|
| `hall_watch.py [--quiet]` | prints every A3144 edge, then once a second pulses/s, magnet pitch and rotor rpm; hand test for magnet polarity |
| `mpu_watch.py [--hz 50] [--range 8]` | WHO_AM_I check, accel in g, gyro in °/s, temperature |
| `vesc_test.py version \| values \| duty D \| rpm E \| current A \| brake A \| stop \| limits` | raw VESC UART protocol (no pyvesc); timed holds resend at 20 Hz and finish with current 0 |
| `rotor_speed.py RPM --seconds S [--ramp_rpm_s R]` | outer loop: rotor rpm from the magnets, eRPM command to the VESC; feedforward `pole_pairs × belt_ratio` plus PI trim; stops on loss of hall pulses |

`vesc_test.py limits [--store]` writes the VESC's limit fields over UART with `COMM_SET_MCCONF_TEMP`: motor-current scale (0–1 on the Motor Current Max set in VESC Tool), battery current max / regen, max eRPM, max duty, max watts. Defaults: `batt_max 8`, `batt_min -1`, `erpm_max 30000`, `duty_max 0.95`. Try without `--store` first; the field order is from `commands.c` and a wrong payload stored to flash leaves the motor unable to spin until it's rewritten.

## VESC Tool settings

Menu names are from the VESC Tool mobile app: **Motor Cfg** has two dropdowns, a section (General, FOC, PID Controllers, ...) and a page inside it.

**Motor detection.** Run the FOC setup wizard (Setup Motors FOC) once, and again after any change to the motor, its wiring or the VESC. It measures resistance, inductance and flux linkage and builds the hall sensor table. Values measured on this rotor (Flipsky 7070, 2026-11-22): R 5.93 mΩ, L 20.4 µH, Lq-Ld 6.43 µH, flux linkage 4.77 mWb, sensors: hall.

The wizard overwrites the current limits (it set Motor Current Max to 212 A) and the battery cutoffs. Set them again afterwards.

| Where | Setting | Value | Why |
|---|---|---|---|
| General > Current | Motor Current Max | 30 A | test limit without blades |
| General > Current | Motor Current Max Brake | -30 A | motor-side limit; does not by itself push current into the supply |
| General > Current | Absolute Maximum Current | 60 A | fault threshold on instantaneous phase current; about 2 x Motor Current Max |
| General > Current | Battery Current Max | 16 A | 80 % of the 20 A bench supply, so the VESC limits before the supply does |
| General > Current | Battery Current Max Regen | -1 A | a bench supply cannot absorb current |
| General > Voltage | Battery Voltage Cutoff Start / End | 18 V / 16 V | the cutoffs protect a battery; on a bench supply they only need to be below the lowest supply setting. Below Cutoff End the VESC holds the current at zero and reports no fault |
| General > RPM | Max ERPM | `rpm_max × belt_ratio × motor_pole_pairs` plus a margin | hard ceiling that does not depend on the Pi |
| FOC | Sensor Mode | Hall Sensors | as detected; the VESC uses the halls below Sensorless ERPM and its observer above |
| FOC | Phase Filter Enable | off | the Flipsky 75-series hardware has no usable phase filters; with it on, the observer loses the rotor angle at low speed |
| PID Controllers | Speed PID: Allow Braking | off | the speed PID then never applies braking torque (hub threads, regen) |
| App Cfg > General | App to Use | UART, 115200 baud (= `vesc_baud`) | |
| App Cfg > General | Timeout / Timeout Brake Current | 500 ms / 0 A | if the Pi, the program or the UART stops, the VESC releases the motor after 500 ms |

- **Shared supply:** the hub board and the VESC run from one supply at 42.0 V. Do not go higher: the hub's input TVS (SMCJ40A) starts conducting at 44.4 V.
- `tools/vesc_test.py limits --batt_max 16 --batt_min -1 --store` writes the battery current limits over UART instead.
- povd_ctl never commands braking. With Battery Current Max Regen at -1 A and Allow Braking off, the VESC cannot brake hard on its own either.
- Check after any change (service stopped): `python3 ~/povd/tools/vesc_test.py rpm 2960 --seconds 10` and `rpm 3700`. The motor current must stay flat (about 2.7 A with the belt on, no blades) through the whole ramp and hold. A current that climbs while the speed stalls means the VESC has lost the rotor angle: rerun detection and check the phase filter setting. See `BENCH_LOG.md`, 2026-11-22.
- Symptom "Run does nothing, 0 A, no fault, then an rpm-tracking trip": check `v_in` in the live table against the battery cutoffs.

## Web UI (port 8080)

Every label is the config key, CSV column or websocket field of the same name.

**Header**
- Mode badge: `IDLE`, `RUN`, `STOP` or `TRIP`, plus `(PAUSED)` while the ramp is held.
- `SIMULATION` badge when started with `--sim`.
- **E-STOP** (also the space bar): hard trip, 0 A, rotor coasts.
- Red banner: the trip kind and reason. It stays until **Reset trip**.
- Pause banner: why the ramp paused or retreated, with **Add X-Y to rpm_avoid and continue** (retreat only), **Resume** and **Stop**.

**Speed**
- `rpm_target`: rotor rpm to ramp to. `ramp_rate_rpm_s`: speed-up rate.
- **Run** starts or retargets. **Hold** freezes the target at the current command. **Stop** sets 0 A (coast). **Reset trip** clears a trip once the rotor is below `rpm_release`.

**Live** (updated 10 times a second)

| Row | Meaning |
|---|---|
| `rpm` | rotor rpm used by the controller: from the once-per-rev pulses when one arrived in the last second, else `rpm_vesc` |
| `rpm_cmd` | rotor rpm currently commanded to the VESC (the ramp position) |
| `rpm_vesc` | rotor rpm from the VESC: eRPM ÷ `motor_pole_pairs` ÷ `belt_ratio` |
| `opr_rpm` | rotor rpm from the hall pulses on the big gear (4 pulses + 1 gap per rev); keeps its last value after the rotor stops |
| `opr_pattern_errors` | revolutions whose pulse pattern did not match `opr_positions` / `opr_missing`; should stay near 0 |
| `a1x_g` | vibration amplitude at exactly rotor speed (1x), in g: the unbalance signal |
| `a1x_deg` | phase of the 1x vibration relative to the once-per-rev index; `—` without index pulses |
| `rms_g` | broadband vibration RMS, 2–200 Hz, in g |
| `ns_g` | largest spectrum peak that is not at 1x or a harmonic (non-synchronous), in g |
| `ns_hz` | frequency of that peak |
| `ns_tau_s` | time for `ns_g` to grow by e (2.7 x) at its current rate; `—` when it is not growing |
| `slope_n` | exponent N in a1x ∝ rpm^N over the last 150 rpm of ramp; 2 is plain unbalance, larger means a resonance is ahead |
| `launching` | true while the motor is on `launch_current_a` (only with `launch_rpm` > 0) |
| `in_band` | true while `rpm_cmd` is inside an `rpm_avoid` band |
| `motor_current_a`, `input_current_a` | VESC motor (phase) current and supply current |
| `v_in`, `duty` | VESC supply voltage and PWM duty |
| `temp_fet_c`, `temp_motor_c` | VESC MOSFET and motor temperature |
| `fault` | VESC fault code name; `NONE` when healthy |
| `imu_rate_hz`, `imu_age_s` | accelerometer sample rate and age of the newest sample |
| `vesc_age_s`, `vesc_errors` | age of the newest VESC telemetry and count of bad UART frames |
| `log` | CSV file of the current run |

`a1x_g`, `rms_g` and `ns_g` turn amber at 70 % of their trip limit; `fault` turns red on any VESC fault.

**Balance**: the balance-run buttons, the table of recorded runs (`a1x_g`, phase, rpm, revolutions averaged), the computed correction and the list of fitted masses. See Balancing below.

**Plots**

| Plot | Shows |
|---|---|
| rpm vs time | last 120 s of `rpm`, `rpm_cmd`, `rpm_target`; `rpm_avoid` bands shaded |
| vibration vs time (g) | `a1x_g`, `rms_g`, `ns_g` with the trip limits as dashed lines |
| a1x_g vs rpm (resonance map) | every sample of this session as a dot, 1x amplitude against rpm; a resonance is a peak; `rpm_avoid` bands shaded |
| spectrum (g peak) | the current vibration spectrum; vertical lines at 1x and its harmonics, dashed line at the non-synchronous peak |
| 1x vector | the live 1x vibration as amplitude and phase, plus the vector of each balance run; balancing moves the live vector to the centre |
| events | timestamped log of runs, pauses, retreats, trips and config changes |

**Config (povd.conf)**: every key with its description; **Save** writes it to `povd.conf`. Keys marked "restart to apply" are read once at start.

## Speed and protection

**Modes:** `idle`, `run`, `stop`, `trip`.

- **Launch (off by default, `launch_rpm = 0`):** when on, from standstill Run drives the motor at `launch_current_a` until the rotor passes `launch_rpm`, then switches to rpm control. This skips rpm control in the rough low-speed band. Targets below `launch_rpm` are raised to it. Soft trip if `launch_rpm` is not reached within `launch_timeout_s`. `launch_rpm = 0` turns launch off.
- **Run** ramps `rpm_cmd` toward `rpm_target`:
  - starts from the measured rpm (no step; the VESC runs on the motor's hall sensors at low speed);
  - goes up at `ramp_rate_rpm_s`;
  - a lower target (new Run, retreat, band edge) is reached by coasting at 0 A, then rpm control resumes.
- **Stop** sets 0 A; the rotor coasts to idle.
- **The rotor is never braked.** Stop, every trip and every slow-down are a coast: no braking torque on the hub threads and no regen into the supply.

| Condition | Key | Action |
|---|---|---|
| 1x vibration amplitude | `vib_1x_limit_g` | soft trip |
| Broadband RMS 2–200 Hz | `vib_rms_limit_g` / `vib_hard_limit_g` | soft / hard trip |
| Largest non-synchronous peak (ground resonance, flutter, loose parts) | `vib_nonsync_limit_g` | soft trip |
| Non-synchronous peak growing exponentially | `vib_growth_limit_s` | soft trip |
| 1x rising faster than rpm^N while ramping (resonance ahead) | `vib_1x_slope_limit`, `resonance_action` | `pause`: ramp holds; Resume (no further pauses this run) or Stop. `retreat`: drops `resonance_retreat_rpm`, suggests a band `resonance_band_rpm` wide; Add band and continue, Resume, or Stop |
| Non-synchronous peak growing, with `resonance_action = retreat` | `vib_growth_limit_s` | first time: retreat as above; growing again after the retreat: soft trip |
| Listed resonance bands | `rpm_avoid`, `avoid_cross_rpm_s` | a target inside a band moves to the nearer edge; ramps cross bands at `avoid_cross_rpm_s`; slope and growth checks are skipped while crossing (absolute limits still trip). Bands are shaded on the rpm and resonance-map plots |
| rpm not following the command | `rpm_track_err_pct`, `rpm_track_time_s` | soft trip |
| Motor current for 0.5 s | `motor_current_limit_a` | soft trip |
| FET / motor temperature | `temp_fet_limit_c`, `temp_motor_limit_c` | soft trip |
| VESC fault code, VESC telemetry lost | | hard trip |
| Accelerometer data lost | `sensor_timeout_s` | soft trip |
| Once-per-rev pulses missing | `opr_timeout_revs` | soft trip |
| No browser connected while running | `ui_deadman_s` | soft trip |
| E-STOP button | | hard trip |

**Trip action:** soft and hard trips both set 0 A and the rotor coasts.
- A trip latches. Reset trip is accepted once the rotor is below `rpm_release`.

Use **Stop** or **E-STOP** to leave a resonance. Ground resonance is limited to a speed band, so dropping rpm ends it; holding speed inside it does not.

Every run writes a CSV to `log_dir`, at 4 rows/s. The columns are the same keys as the UI.

## Balancing

Masses go at `balance_radius_mm`. Angles are in degrees, measured in the direction of rotation:
- with a once-per-rev sensor: from the magnet;
- without one: from any reference you choose (e.g. blade 1), used the same way every time.

All runs are made at `balance_rpm`. The sequence for each run:
1. spin up;
2. wait `balance_settle_s`;
3. average `balance_avg_s`;
4. stop so you can fit masses.

After fitting or removing any mass, enter it under **Record fitted**, so the record of what was on the rotor stays correct.

**With once-per-rev (vector method):**
1. Run baseline.
2. Fit a trial mass (`trial_g` at `trial_deg`) and record it.
3. Run trial. The trial should change the 1x vector by 20–100 %; the result shows this.
4. Compute. Either remove the trial and fit the correction, or leave the trial on and fit the alternative mass shown.
5. Run check.
6. The influence coefficient is saved in `balance.json`. From then on, one Run check plus Trim gives the next correction directly. This stays valid while `balance_rpm` and the mount don't change.

**Without once-per-rev (4-run method):**
1. Run baseline.
2. With the same trial mass at `trial_deg`, `trial_deg+120` and `trial_deg+240`, run trial_a, trial_b and trial_c.
3. Remove the trial and Compute.

`balance_positions_deg` (e.g. `0,90,180,270`) splits the correction onto the two fixed positions on either side of it.

In simulation, Record fitted applies the mass to the simulated rotor. The simulated unbalance is 1.2 g at 250° (at 100 mm) to cancel.

## Simulator

`--sim` replaces the hardware with a model:
- 1.2 g unbalance at 100 mm;
- a motor that accelerates on a current command (launch) and coasts at 0 A;
- a 4 Hz rigid-body mount mode and a 27.5 Hz structural mode, peaking near 1650 rpm;
- an unstable non-synchronous mode between 1700 and 1850 rpm;
- 9 mg sensor noise.

The simulated VESC is driven through the real UART protocol code. Use it to try the trip limits and the balance procedure before the rotor is built.

## Files

| File | |
|---|---|
| `povd_ctl/vesc.py` | VESC UART protocol and poll / keepalive thread |
| `povd_ctl/imu.py` | MPU-6050 FIFO reader, sample timestamps |
| `povd_ctl/opr.py` | once-per-rev GPIO edges (libgpiod v1 and v2) |
| `povd_ctl/analysis.py` | 1x lock-in, spectrum, RMS, non-synchronous peak, growth and slope estimators |
| `povd_ctl/balance.py` | vector and 4-run balancing, split onto fixed positions |
| `povd_ctl/controller.py` | modes, ramp, coast, launch, retreat, trips, balance-run sequencing, CSV log |
| `povd_ctl/avoid.py` | `rpm_avoid` band parsing and target adjustment |
| `povd_ctl/web.py`, `static/index.html` | aiohttp server and the UI |
| `povd_ctl/sim.py` | simulator |
| `systemd/povd-ctl.service` | systemd unit: start at boot |
