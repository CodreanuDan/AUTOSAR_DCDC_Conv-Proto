"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

@testcase("DIAG_006", "Relays follow the control DIDs", tags=["uds", "io"])
def diag_006(t):
    for which, sig in (("in", "RelInStat"), ("out", "RelOutStat")):
        t.step(f"relay {which} on / off")
        t.ecu.relay(which, True)
        t.wait(sig, lambda v: v == 1, 2.0, f"{sig} = ON")
        t.ecu.relay(which, False)
        t.wait(sig, lambda v: v == 0, 2.0, f"{sig} = OFF")
        
        
@testcase("DIAG_007", "Hard reset 11 01: default session, cause 5, relays off",
    tags=["uds", "reset", "slow"])
def diag_007(t):
    u = t.ecu.uds
    t.ecu.set_setpoint(14)
    u.extended_session()
    t.step("11 01")
    u.ecu_reset(0x01)
    u.wait_after_reset()
    u.ensure_kl15()
    t.expect_eq(u.read_session(), 0x01, "default session after hard reset")
    t.expect_eq(u.read_did(0x0130, 1)[0], 5, "reset cause = UDS hard reset")
    t.expect_eq(t.ecu.sig("RelInStat"), 0, "relay in off after reset")
    t.expect_eq(t.ecu.sig("RelOutStat"), 0, "relay out off after reset")

@testcase("DIAG_008", "11 xx with unsupported sub-function is rejected", tags=["uds"])
def diag_008(t):
    t.expect_nrc(lambda: t.ecu.uds.request(bytes([0x11, 0x03])), 0x12, "11 03 -> NRC 0x12")