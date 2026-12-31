# povd

Rotor POV LED display: two heli blades, up to 4 clocked LED strips per blade, ESP32-S3 (Waveshare ESP32-S3-Zero) on a hub board, 24 V in through a brush slip ring, quadrature encoder disk for angle.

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

## Layout

- `docs/hub-board.md`: hub board requirements, power budget, part selection, pin map
- `hw/povd-hub/`: KiCad project for the hub board
- `fw/`: ESP32-S3 firmware (ESP-IDF)
- `pi/`: Pi Zero controller: VESC speed ramp (coast-only stops), vibration protection, resonance avoidance, balancing, web UI (see `pi/README.md`); bring-up results in `pi/BENCH_LOG.md`
- `tools/`: bench scripts for the Pi (hall sensor, MPU-6050, VESC UART, rotor speed loop) and the `hall_check` Arduino sketch
