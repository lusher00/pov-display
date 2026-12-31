# povd

POVD is a rotor that draws pictures in the air. Four 600 mm blades each carry a strip of 100 LEDs. As they spin, the LEDs change color at each angle, and your eye blends them into a full, round image.

## Hub board

| Top | Bottom |
|---|---|
| [![Hub board, top, angled](hw/povd-hub/renders/povd-hub-top-angled.png)](hw/povd-hub/renders/povd-hub-top-angled.png) | [![Hub board, bottom, angled](hw/povd-hub/renders/povd-hub-bottom-angled.png)](hw/povd-hub/renders/povd-hub-bottom-angled.png) |
| [![Hub board, top](hw/povd-hub/renders/povd-hub-top.png)](hw/povd-hub/renders/povd-hub-top.png) | [![Hub board, bottom](hw/povd-hub/renders/povd-hub-bottom.png)](hw/povd-hub/renders/povd-hub-bottom.png) |

KiCad project in [`hw/povd-hub/`](hw/povd-hub/), design notes in [`docs/hub-board.md`](docs/hub-board.md).

## Simulator

[![Rotor simulator spinning up until the picture forms](docs/img/povd-sim.gif)](https://lusher00.github.io/pov-display/tools/sim/povd-sim.html)

**[Run the simulator in your browser](https://lusher00.github.io/pov-display/tools/sim/povd-sim.html)**. The controls are described in [`tools/sim/README.md`](tools/sim/README.md).

[![Simulator page: controls, display and readout](docs/img/povd-sim-page.png)](https://lusher00.github.io/pov-display/tools/sim/povd-sim.html)

## How it works

### Drive

A Flipsky 7070 e-board motor and a 75200 VESC controller drive the rotor through a custom belt reduction. A 26-tooth pulley on the motor turns a 55-tooth pulley on the rotor through a 75-tooth XL belt, for a ratio of about 2.1 to 1.

I already had a belt I wanted to use, so I wrote [beltsolve](https://github.com/lusher00/beltsolve) to design around it. You lock whatever is already fixed, such as a pulley, the center distance, the belt or a target ratio, and it gives you a table of drives that work, best fit first. It comes with an OpenSCAD script for printing the pulleys.

The large pulley is 3D printed, with a pocket for an M8 nut and five more for the speed sensor magnets. It's locked to a length of M8 all-thread with a pair of jam nuts.

| Motor pulley, 26 teeth | Rotor pulley, 55 teeth | Magnet side |
|---|---|---|
| ![26-tooth motor pulley](docs/img/pulley-26t.png) | ![55-tooth rotor pulley, top](docs/img/pulley-55t-top.png) | ![55-tooth rotor pulley, magnet side](docs/img/pulley-55t-magnets.png) |

### Motor speed

The drive side needs its own sensor, so the five magnets in the large pulley pass a Hall-effect sensor in the bearing block. The sensor only responds to one pole, and one magnet is in backwards. Each turn therefore gives four pulses and a gap where the fifth should be, and that missing pulse is the index. A Raspberry Pi reads it and closes the speed loop through the VESC.

### Slip ring

Power reaches the rotor through a homemade slip ring. A brush housing holds four carbon brushes against four copper rings, each a 10 x 20 x 1 mm section of copper tube. The rings are wired in pairs, two for supply and two for ground. The wires are soldered to the rings, which sit on a 3D-printed sleeve that separates them from the all-thread.

### Hub

The hub runs on 42 V, which keeps the current through the brushes low for better efficiency and less heat. A custom board in the hub steps that down to a high-current 5 V supply for the LEDs. An ESP32-S3 drives up to eight strips independently and monitors the board's input current. The Pi sends it pictures over WiFi.

### Knowing the blade angle

A stationary ring at the top of the bearing housing has 31 evenly spaced slots and a gap where a 32nd would be. The gap marks the start of each turn. An optical interrupter in the hub reads the ring as it spins, giving 62 edges per revolution.

One interrupter would be enough, but a second one opposite keeps the hub balanced. It isn't exactly opposite: it's 8.4° off from 180°, which puts the two signals in quadrature, so the hub can also tell which way it's turning. That's not needed at all. Consider it an exercise for the student.

### Balancing

I expected this to be hard to balance, so I put an accelerometer in the bearing block. Together with the index pulse, it shows how much the rotor is out of balance and where. It turned out I'd built it balanced. Now it's just there to shut things down if the rotor hits a nasty vibration, and that hasn't happened either.

## Layout

- `docs/hub-board.md`: hub board requirements, power budget, part selection, pin map
- `hw/povd-hub/`: KiCad project for the hub board
- `fw/`: ESP32-S3 firmware (ESP-IDF)
- `pi/`: Pi Zero controller: VESC speed ramp (coast-only stops), vibration protection, resonance avoidance, balancing, web UI (see `pi/README.md`); bring-up results in `pi/BENCH_LOG.md`
- `tools/`: bench scripts for the Pi (hall sensor, MPU-6050, VESC UART, rotor speed loop) and the `hall_check` Arduino sketch
