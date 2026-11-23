# Rotor bring-up — bench log

Every run, appended. Scripts are in `../tools/`.

Fixed across all of these unless noted: 29.2 V from one bench supply (30 V / 10 A),
Flipsky 7070 (7 pole pairs), 26T driver / 55T driven XL belt, rotor fitted with
blades, no fairing. VESC fw as reported by `vesc_test.py version`.

## 2026-10-28

Hardware checks, all passed:

| Check | Result |
|---|---|
| A3144 on GPIO4, 5 V supply, 4.7 k pull-up to 3.3 V | HIGH with no magnet; south pole at the branded face pulls LOW; north does nothing |
| Magnets in the 55T pulley | 4 of 5 pockets detected per revolution (index magnet north-out ignored), 31–32 pulses/s at 475 rpm, no missed pulses |
| GY-521 on I2C1 | `i2cdetect` shows 0x68 after `dtparam=i2c_arm=on`; WHO_AM_I 0x68 |
| VESC UART on `/dev/serial0` | `version` answers after `disable-bt`, console off cmdline.txt, getty disabled |

Open-loop and VESC speed-loop runs (`vesc_test.py`):

| cmd | eRPM | duty | Im (A) | Iin (A) | rotor rpm (hall) | note |
|---|---|---|---|---|---|---|
| duty 0.03 | 0 | 0.03 | 0 | 0 | 0 | under 1 V phase, does not start |
| duty 0.10 | 2850 ±100 | 0.10 | 10.8 | 0.49 | — | cogging/belt drag open loop |
| rpm 7000 | 7000 ±5 | 0.219 | 1.35 | 0.24 | 475 | eRPM/rotor = 14.74 = 7 × 2.105 → belt ratio confirmed 55/26 |

## 2026-10-29

Outer loop on rotor rpm (`rotor_speed.py`, kp 2, ki 4):

| target | ramp (rpm/s) | limits | result |
|---|---|---|---|
| 475 | 200 | VESC Tool defaults | at setpoint 260 → Im 17 → 49 A, Iin 4.3 A for a few ms, UNDER_VOLTAGE, VESC dropped the motor, loop recovered and held 475 (err −2 rpm after 15 s, 1.5 A, 8 W) |
| — | — | `limits --store` with wrong field order | max eRPM 8, max duty −30000 stored; motor would not spin. Rewritten with the `commands.c` order. |
| — | — | `limits --store`: batt_max 8, batt_min −1, erpm_max 30000, duty_max 0.95 | written and acknowledged |
| rpm 3000 (VESC loop) | — | as above | hunts 275–4175 eRPM, duty climbing to 0.21; tach rate steady, so the motor is at roughly constant speed and the VESC speed loop is cycling at low speed |
| duty 0.10 | — | as above | 2850 eRPM steady, same as yesterday: observer and motor fine |
| rpm 7000 (VESC loop) | — | as above | 7000 ±4, 1.55 A, 0.28 A in: clean |

## 2026-11-21 / 22: rough band at 180–300 rotor rpm, cause and fix

Symptom: rough running between about 2700 and 4400 eRPM (180–300 rotor rpm), clean above.
povd_ctl hard-tripped at 3.56 g RMS about 250 rpm into a 50 rpm/s ramp. No blades fitted.
Supply: 60 V / 20 A bench supply, 43.5 V at the VESC.

`vesc_test.py rpm 2960 / 3700 / 4440`, belt on:
- up to 2700 eRPM: 2.4 A, tracking;
- 2700–3600 eRPM: speed stalled, motor current rose steadily from 2.5 A to 73 A, then the
  rotor jumped to 7077 eRPM and the current fell to 2.6 A. That jump is the 3.56 g event;
- 4440 eRPM hold: 2.5 A, steady.

Current rising with no torque means the VESC's rotor angle was wrong in that band.
Lowering Sensorless ERPM to 2000 moved the start of the rough band down to 1800 eRPM, so
the observer was the bad angle source below about 4400 eRPM. Sensorless duty runs were
rough in the same band.

Fix, applied together (not separated):
1. reran the FOC wizard: R 5.93 mΩ, L 20.4 µH, Lq-Ld 6.43 µH, flux linkage 4.77 mWb, hall sensors;
2. Phase Filter Enable off (Flipsky 75200);
3. current limits set again after the wizard (it wrote Motor Current Max 212 A): 30 / -30 / 60 A
   motor, 16 / -1 A battery, for the 60 V 20 A supply.

After: `rpm 2960` and `rpm 3700` hold within ±20 eRPM at 2.6–2.9 A, flat through the whole
ramp from 600 eRPM. The low-speed limit noted on 2026-10-29 below no longer applies.

The wizard also set the battery cutoffs for a 12-cell pack. With the supply at 23.9 V the
VESC then held the current at zero with no fault, and povd_ctl tripped on rpm tracking.
Cutoffs set to 18 / 16 V. The hub board and the VESC share the supply at 42.0 V (the hub's
input TVS limits it; see `docs/hub-board.md`).

povd_ctl changes from this session: `rpm_avoid` bands and `resonance_action = retreat`;
Run ramps from the measured rpm (no step to `rpm_start`); stop, trips and slow-downs always
coast (no braking, for the hub threads and the supply); optional current launch
(`launch_rpm`, off); runs at boot as the `povd-ctl` systemd service.

Hub board, same session: the firmware panicked on the first ENC_A edge (float compare in the
interrupt handler). Fixed; both optical inputs count 62 edges per rev, quadrature gives about
120 counts per rev with a steady direction.

## What the map says so far

**The supply, not the VESC, set the first limit.** A bench supply's regulation
loop is tens of ms and its output capacitance is small; a 0.3 → 4 A step sags the
bus until the loop catches up, and the VESC sees it within one PWM cycle. The
supply's meter never showed more than 2 A because it averages. Battery current
max 8 A keeps the VESC from asking for more than the supply has; a 2200–4700 µF
63 V electrolytic at the VESC input covers the supply's response time. Not yet
fitted.

*(Superseded 2026-11-22: fixed by re-detection and phase filter off, see above.)*
**The VESC speed loop is not usable below about 4000 eRPM** with the current
PID and the sensorless observer. 7000 is clean. `rpm_start` in `povd.conf` is
150 rotor rpm = 2200 eRPM, inside the hunting band; either raise it to ~300 or
tune the VESC speed PID at low speed.

**Belt ratio and pole pairs are confirmed** from the hall count: 7000 eRPM gives
475 rotor rpm. `belt_ratio = 2.115` in `povd.conf`.

**At this ratio and 29.2 V:** 1000 rotor rpm = 14 700 eRPM ≈ 46 % duty; 1500 rpm
= 22 100 eRPM ≈ 69 %. Both fit on one supply; the series pair is for headroom.

## Rejected

- *The loop gains caused the first UNDER_VOLTAGE.* The eRPM command at that
  moment was 4021 against a measured 3080, a modest error; the current spike
  came from the VESC's own speed PID taking its full motor current allowance to
  follow a 200 rpm/s ramp. Same event would happen with `vesc_test.py rpm`
  alone.
