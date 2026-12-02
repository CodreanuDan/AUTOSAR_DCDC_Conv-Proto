"""UDS 0x31 test routines 0x0201 .. 0x0206."""
import time

from core.test_framework import testcase

ST_NAME = {0: "not run", 1: "running", 2: "completed", 3: "stopped", 4: "aborted"}
RUNNING, COMPLETED, STOPPED, ABORTED = 1, 2, 3, 4


def _wait_end(t, rid, timeout, names=()):
    """Polls 31 03 until the routine is over while sampling cyclic signals. Returns (status, step, samples)."""
    u = t.ecu.uds
    samples = {n: [] for n in names}
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for n in names:
            try:
                samples[n].append(t.ecu.sig(n))
            except Exception:
                pass
        st, step = u.routine_result(rid)
        if st != RUNNING:
            return st, step, samples
        time.sleep(0.1)
    return RUNNING, -1, samples


#@testcase("RTN_001", "Start needs the extended session", tags=["routine", "uds"])
def rtn_001(t):
    t.ecu.pid(False)
    t.ecu.default_session()
    t.expect_nrc(lambda: t.ecu.uds.routine_start(0x0201), 0x7F, "31 01 0201 in default session -> NRC 0x7F")
    st, _ = t.ecu.uds.routine_result(0x0201)
    t.check(st != RUNNING, "routine is not running", ST_NAME.get(st))


#@testcase("RTN_002", "Unknown routine / sub-function", tags=["routine", "uds"])
def rtn_002(t):
    u = t.ecu.uds
    t.ecu.ext_session()
    t.expect_nrc(lambda: u.routine_start(0x0300), 0x31, "31 01 0300 -> request out of range")
    t.expect_nrc(lambda: u.routine_result(0x0200), 0x31, "31 03 0200 -> request out of range")
    t.expect_nrc(lambda: u.request(bytes([0x31, 0x09, 0x02, 0x01])), 0x12, "31 09 0201 -> sub-function not supported")


#@testcase("RTN_003", "PID mode precondition", tags=["routine", "uds"])
def rtn_003(t):
    u = t.ecu.uds
    t.step("PID enabled: PWM routine must be refused")
    t.ecu.pid(True)
    t.expect_nrc(lambda: u.routine_start(0x0201), 0x22, "0201 with PID enabled -> conditions not correct")
    t.expect_nrc(lambda: u.routine_start(0x0205), 0x22, "0205 with PID enabled -> conditions not correct")
    t.step("PID disabled: PID routine must be refused")
    t.ecu.pid(False)
    t.expect_nrc(lambda: u.routine_start(0x0203), 0x22, "0203 with PID disabled -> conditions not correct")
    t.expect_nrc(lambda: u.routine_start(0x0204), 0x22, "0204 with PID disabled -> conditions not correct")


#@testcase("RTN_004", "Boost PWM sweep runs to completion", tags=["routine", "pwm", "slow"])
def rtn_004(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    t.step("31 01 0201")
    st, step = u.routine_start(0x0201)
    t.expect_eq(st, RUNNING, "start answers 'running'")
    t.wait("Routine", lambda v: v == 1, 2.0, "frame A8 shows routine 1")
    st, step, s = _wait_end(t, 0x0201, 10.0, ["DutyB", "DutyA"])
    t.expect_eq(st, COMPLETED, "routine completed", ST_NAME.get(st))
    t.expect_eq(step, 10, "10 steps done")
    if s["DutyB"]:
        t.expect_near(min(s["DutyB"]), 10.0, 6.0, "duty B swept down to about 10 %")
        t.expect_near(max(s["DutyB"]), 90.0, 12.0, "duty B started at about 90 %")
    t.wait("Routine", lambda v: v == 0, 2.0, "frame A8 shows no routine")
    t.wait("DutyB", lambda v: v > 90.0, 2.0, "duty B back at pass-through")


#@testcase("RTN_005", "Buck PWM sweep sweeps duty A", tags=["routine", "pwm", "slow"])
def rtn_005(t):
    t.ecu.pid(False)
    t.ecu.uds.routine_start(0x0202)
    st, step, s = _wait_end(t, 0x0202, 10.0, ["DutyA"])
    t.expect_eq(st, COMPLETED, "routine completed", ST_NAME.get(st))
    if s["DutyA"]:
        t.expect_near(min(s["DutyA"]), 10.0, 6.0, "duty A swept down to about 10 %")


#@testcase("RTN_006", "Stop (31 02) ends the routine", tags=["routine"])
def rtn_006(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    u.routine_start(0x0201)
    time.sleep(1.2)
    t.step("31 02 0201")
    st, step = u.routine_stop(0x0201)
    t.expect_eq(st, STOPPED, "status 'stopped'", ST_NAME.get(st))
    t.check(1 <= step <= 4, "stopped after a few steps", f"step {step}")
    t.wait("Routine", lambda v: v == 0, 2.0, "frame A8 shows no routine")
    t.wait("DutyB", lambda v: v > 90.0, 2.0, "duty restored")


#@testcase("RTN_007", "Only one routine at a time", tags=["routine"])
def rtn_007(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    u.routine_start(0x0201)
    t.expect_nrc(lambda: u.routine_start(0x0202), 0x22, "second start while running -> conditions not correct")
    u.routine_stop(0x0201)


#@testcase("RTN_008", "Leaving the extended session aborts the routine", tags=["routine", "session"])
def rtn_008(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    u.routine_start(0x0201)
    time.sleep(0.6)
    t.step("10 01")
    u.default_session()
    st, step = u.routine_result(0x0201)
    t.expect_eq(st, ABORTED, "status 'aborted'", ST_NAME.get(st))
    t.wait("Routine", lambda v: v == 0, 2.0, "frame A8 shows no routine")


#@testcase("RTN_009", "Changing the PID mode aborts the routine", tags=["routine"])
def rtn_009(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    u.routine_start(0x0201)
    time.sleep(0.6)
    t.step("PID back on while the PWM routine runs")
    t.ecu.pid(True)
    time.sleep(0.4)
    st, step = u.routine_result(0x0201)
    t.expect_eq(st, ABORTED, "status 'aborted'", ST_NAME.get(st))


#@testcase("RTN_010", "Boost PID routine moves the setpoint and restores it", tags=["routine", "pid", "slow"])
def rtn_010(t):
    u = t.ecu.uds
    t.ecu.pid(True)
    t.ecu.set_setpoint(12)
    time.sleep(0.5)
    sp0 = t.ecu.sig("Setpoint")
    t.step("31 01 0203")
    u.routine_start(0x0203)
    st, step, s = _wait_end(t, 0x0203, 10.0, ["Setpoint"])
    t.expect_eq(st, COMPLETED, "routine completed", ST_NAME.get(st))
    if s["Setpoint"]:
        t.check(max(s["Setpoint"]) > sp0 + 5, "setpoint was stepped up", f"start {sp0:g}, max {max(s['Setpoint']):g}")
    t.wait("Setpoint", lambda v: abs(v - sp0) < 0.6, 2.0, "setpoint restored")


#@testcase("RTN_011", "Buck PID routine moves the setpoint and restores it", tags=["routine", "pid", "slow"])
def rtn_011(t):
    u = t.ecu.uds
    t.ecu.pid(True)
    t.ecu.set_setpoint(12)
    time.sleep(0.5)
    sp0 = t.ecu.sig("Setpoint")
    u.routine_start(0x0204)
    st, step, s = _wait_end(t, 0x0204, 10.0, ["Setpoint"])
    t.expect_eq(st, COMPLETED, "routine completed", ST_NAME.get(st))
    if s["Setpoint"]:
        t.check(min(s["Setpoint"]) < sp0 - 3, "setpoint was stepped down", f"start {sp0:g}, min {min(s['Setpoint']):g}")
    t.wait("Setpoint", lambda v: abs(v - sp0) < 0.6, 2.0, "setpoint restored")


#@testcase("RTN_012", "Relay toggle routines", tags=["routine", "io", "slow"])
def rtn_012(t):
    u = t.ecu.uds
    t.ecu.pid(False)
    for rid, sig in ((0x0205, "RelInStat"), (0x0206, "RelOutStat")):
        t.step(f"31 01 {rid:04X}")
        u.routine_start(rid)
        st, step, s = _wait_end(t, rid, 14.0, [sig])
        t.expect_eq(st, COMPLETED, f"{rid:04X} completed", ST_NAME.get(st))
        v = s[sig]
        flips = sum(1 for a, b in zip(v, v[1:]) if a != b)
        t.check(flips >= 10, f"{sig} toggled", f"{flips} transitions seen")