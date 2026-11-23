import math, cmath, struct, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from povd_ctl import vesc as V, balance as B, analysis as A


def test_crc():
    assert V.crc16(b'123456789') == 0x31C3          # CRC-16/XMODEM check value


def test_frame_roundtrip():
    d = V.Deframer()
    pkts = d.feed(b'\x00\xff' + V.cmd_rpm(12345) + V.cmd_current(-2.5)[:4])
    assert len(pkts) == 1 and pkts[0][0] == V.COMM_SET_RPM
    assert struct.unpack('>i', pkts[0][1:5])[0] == 12345
    long = bytes(300)
    assert d.feed(V.cmd_current(-2.5)[4:] + V.frame(long))[-1] == long


def test_parse_values():
    pl = struct.pack('>Bhhiiiihihiiiiii', 4, 455, 312, 1234, 56, 0, 0, 512, 21000, 241, 0, 0, 0, 0, 77, 77) + b'\x05'
    v = V.parse_values(pl)
    assert abs(v['temp_fet_c'] - 45.5) < 1e-9 and abs(v['motor_current_a'] - 12.34) < 1e-9
    assert v['erpm'] == 21000 and abs(v['v_in'] - 24.1) < 1e-9 and v['fault_name'] == 'OVER_TEMP_FET'


def test_vector_method():
    H = 0.004 * cmath.exp(1j * math.radians(-130))       # g per gram
    U = B.pol(3.0, 70)                                   # actual unbalance as an equivalent mass
    V0 = H * U
    T = B.pol(1.5, 200)
    V1 = H * (U + T)
    r = B.vector_method(V0, V1, 1.5, 200)
    g, deg = r['correction']
    assert abs(g - 3.0) < 1e-9 and abs(((deg - 250) + 180) % 360 - 180) < 1e-6
    keep = B.pol(*r['with_trial_left'][:1], r['with_trial_left'][1]) if False else None


def test_four_run():
    H = 0.004 * cmath.exp(1j * math.radians(40))
    U = B.pol(2.2, 315)
    A0 = abs(H * U)
    angs = [10, 130, 250]
    amps = [abs(H * (U + B.pol(1.0, a))) for a in angs]
    r = B.four_run(A0, amps, 1.0, angs)
    g, deg = r['correction']
    assert abs(g - 2.2) < 1e-6 and abs(((deg - 135) + 180) % 360 - 180) < 1e-4


def test_split():
    s = B.split(2.0, 45, [0, 90, 180, 270])
    assert abs(s[0][0] - math.sqrt(2)) < 1e-9 and s[0][1] == 0 and s[1][1] == 90


def test_one_x_with_pulses():
    fs, f = 1000.0, 20.0
    t = np.arange(0, 3, 1 / fs)
    theta = 2 * math.pi * f * t
    Vtrue = 0.12 * cmath.exp(1j * math.radians(37))
    x = (Vtrue * np.exp(1j * theta)).real + np.random.default_rng(0).normal(0, 0.01, len(t))
    pulses = np.arange(0, 3.0001, 1 / f)
    o = A.one_x(t, x, f, pulses)
    assert abs(o['amp_g'] - 0.12) < 0.003 and abs(o['phase_deg'] - 37) < 2


def test_one_x_search_without_pulses():
    fs = 1000.0
    t = np.arange(0, 2, 1 / fs)
    x = 0.08 * np.cos(2 * math.pi * 21.3 * t + 1)
    o = A.one_x(t, x, 21.0)
    assert abs(o['amp_g'] - 0.08) < 0.004 and abs(o['f_hz'] - 21.3) < 0.1


def test_spectrum_rms_and_nonsync():
    fs = 1000.0
    t = np.arange(0, 2, 1 / fs)
    x = 0.1 * np.cos(2 * math.pi * 20 * t) + 0.05 * np.cos(2 * math.pi * 12.4 * t)
    s = A.spectrum(t, x, 20.0)
    assert abs(s['rms_g'] - math.sqrt(0.1 ** 2 / 2 + 0.05 ** 2 / 2)) < 0.005
    assert abs(s['ns_hz'] - 12.4) < 0.6 and abs(s['ns_g'] - 0.05) < 0.01


def test_pulse_pattern_4_plus_gap():
    from povd_ctl.opr import PulseBuffer
    pb = PulseBuffer(5, 1)
    rev = 60 / 1500.0
    t, idx = 0.0, []
    for k in range(5 * 20):
        pos = k % 5
        if pos == 4:
            continue                    # north-out magnet
        t = (k // 5) * rev + pos * rev / 5 + 1e-5 * ((k * 7) % 3)   # small jitter
        pb.push(t)
        if pos == 0:
            idx.append(t)
    got = list(pb.t)
    assert len(got) >= 18 and all(abs(g - i) < 1e-9 for g, i in zip(got, idx[-len(got):]))
    assert pb.pattern_errors == 0
    assert abs(pb.rpm() - 1500) < 15


def test_pulse_single_magnet():
    from povd_ctl.opr import PulseBuffer
    pb = PulseBuffer(1, 0)
    for k in range(10):
        pb.push(k * 0.05)
    assert len(pb.t) == 10 and abs(pb.rpm() - 1200) < 1e-6


# ---------------------------------------------------------------- rpm_avoid / retreat
from povd_ctl import avoid as AV


def test_avoid_parse_merge_clear():
    b = AV.parse(' 900-950, 580-520 ,560-600')
    assert b == [(520, 600), (900, 950)]
    assert AV.fmt(b) == '520-600,900-950'
    assert AV.clear_target(530, b) == 520 and AV.clear_target(590, b) == 600
    assert AV.clear_target(700, b) == 700 and AV.clear_target(520, b) == 520
    assert AV.add('', 700, 650) == '650-700'
    assert AV.add('1755-1855', 1740, 1840) == '1740-1855'


class _Vesc:
    def __init__(self):
        self.values, self.values_t, self.cmd = None, 0.0, None

    def set_command(self, k, v):
        self.cmd = (k, v)


def _ctl(tmp_path, **kv):
    from povd_ctl.config import Config
    from povd_ctl.controller import Controller
    cfg = Config(str(tmp_path / 'povd.conf'))
    for k, v in kv.items():
        cfg.set(k, v)
    c = Controller(cfg, _Vesc(), None, None, False)
    c.mode, c.rpm_cmd = 'run', 400.0
    return c


def test_ramp_skips_band_fast(tmp_path):
    c = _ctl(tmp_path, rpm_avoid='500-600', ramp_rate_rpm_s=50, avoid_cross_rpm_s=200)
    c.rpm_target = 550                      # inside: goes to the nearer edge (500; tie -> low)
    for _ in range(100):
        c.drive(0.05)
    assert c.rpm_cmd == 500
    c.rpm_target = 800
    t = 0.0
    while c.rpm_cmd < 600:
        c.drive(0.05); t += 0.05
    assert t < 0.6                          # 100 rpm at 200 rpm/s, not 2 s at 50 rpm/s


def test_retreat_and_add_band(tmp_path):
    c = _ctl(tmp_path, resonance_action='retreat', resonance_retreat_rpm=50, resonance_band_rpm=100)
    c.rpm_target = 1000
    c.retreat('test')
    assert c.paused and c.rpm_target == 350 and c.suggest == (400, 500)
    for _ in range(20):
        c.drive(0.05)
    assert c.rpm_cmd < 400                  # slows down while paused
    c.avoid_add(400, 500)
    assert c.cfg['rpm_avoid'] == '400-500' and not c.paused and c.rpm_target == 1000


def test_launch_current_then_rpm(tmp_path):
    import time as _t
    c = _ctl(tmp_path, launch_rpm=320, launch_current_a=15)
    c.mode, c.rpm_cmd = 'idle', 0.0
    c._open_log = lambda: None
    c.vesc.values = dict(erpm=0.0)
    c.vesc.values_t = _t.monotonic()
    c.start_run(200)                         # below launch_rpm -> raised to 320
    assert c.launching and c.rpm_target == 320
    c.start_run(500)
    c.drive(0.05)
    assert c.vesc.cmd == ('current', 15)
    k = c.cfg['motor_pole_pairs'] * c.cfg['belt_ratio']
    c.vesc.values = dict(erpm=330 * k)
    c.drive(0.05)
    assert not c.launching and c.vesc.cmd[0] == 'rpm'
    c.rpm_cmd = 500.0
    c.vesc.values = dict(erpm=500 * k)
    c.start_run(400)                         # lower target: coast, never brake
    c.drive(0.05)
    assert c.vesc.cmd == ('current', 0.0) and c.mode == 'run'
    c.vesc.values = dict(erpm=399 * k)
    c.drive(0.05); c.drive(0.05)
    assert c.vesc.cmd[0] == 'rpm' and c.rpm_cmd == 400
    c.stop()
    c.drive(0.05)
    assert c.vesc.cmd == ('current', 0.0)   # stop is a coast from any speed


def test_launch_timeout_trips(tmp_path):
    import time as _t
    c = _ctl(tmp_path, launch_rpm=320, launch_timeout_s=0.0)
    c.mode, c.rpm_cmd = 'idle', 0.0
    c._open_log = lambda: None
    c.vesc.values = dict(erpm=100.0)
    c.start_run(500)
    c.drive(0.05)
    assert c.mode == 'trip' and 'launch' in c.trip_reason
