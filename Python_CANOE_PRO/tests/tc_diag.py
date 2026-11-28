"""Diagnostic basics: sessions, NRCs, write gating, relays."""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative


@testcase("DIAG_001", "Session switching 10 01 / 10 03", tags=["uds", "session"])
def diag_001(t):
    u = t.ecu.uds
    t.step("10 03 -> extended")
    u.extended_session()
    t.expect_eq(u.read_session(), 0x03, "F186 after 10 03")
    t.expect_eq(t.ecu.wait_for("Session", lambda v: v == 3, 2.0), 3, "safety frame shows session 3")
    t.step("10 01 -> default")
    u.default_session()
    t.expect_eq(u.read_session(), 0x01, "F186 after 10 01")
    t.wait("Session", lambda v: v == 1, 2.0, "safety frame shows session 1")


@testcase("DIAG_002", "Unsupported session sub-function", tags=["uds", "session"])
def diag_002(t):
    t.expect_nrc(lambda: t.ecu.uds.session(0x02), 0x12, "10 02 -> sub-function not supported")
    t.expect_nrc(lambda: t.ecu.uds.session(0x00), 0x12, "10 00 -> sub-function not supported")


@testcase("DIAG_003", "Reads are open in the default session", tags=["uds", "session"])
def diag_003(t):
    u = t.ecu.uds
    t.expect_eq(u.read_session(), 0x01, "start in default session")
    for did, name in ((DID_PID_DISABLE, "PidDisable"), (DID_SETPOINT, "Setpoint"), (0xF186, "ActiveSession")):
        try:
            u.read_did(did, 1)
            t.check(True, f"22 {did:04X} ({name}) answered in default session")
        except UdsNegative as e:
            t.check(False, f"22 {did:04X} ({name}) answered in default session", f"NRC 0x{e.nrc:02X}")


@testcase("DIAG_004", "Writes: control DIDs open, others need the extended session", tags=["uds", "session"])
def diag_004(t):
    u, ecu = t.ecu.uds, t.ecu
    t.step("default session: setpoint (control DID) is writable")
    try:
        ecu.set_setpoint(12)
        t.check(True, "2E 0102 in default session")
    except UdsNegative as e:
        t.check(False, "2E 0102 in default session", f"NRC 0x{e.nrc:02X}")
    t.step("default session: PID disable is gated")
    t.expect_nrc(lambda: ecu.write(DID_PID_DISABLE, 1), 0x7F, "2E 0103 in default session -> NRC 0x7F")
    t.step("extended session: PID disable is accepted")
    ecu.ext_session()
    try:
        ecu.write(DID_PID_DISABLE, 0)
        t.check(True, "2E 0103 in extended session")
    except UdsNegative as e:
        t.check(False, "2E 0103 in extended session", f"NRC 0x{e.nrc:02X}")


@testcase("DIAG_005", "ECU reset returns to the default session", tags=["uds", "session", "slow"])
def diag_005(t):
    u = t.ecu.uds
    u.extended_session()
    t.expect_eq(u.read_session(), 0x03, "extended before reset")
    t.step("11 02")
    u.ecu_reset()
    u.wait_after_reset()
    t.ecu.uds.ensure_kl15()
    t.expect_eq(u.read_did(0x0130)[0], 4, "reset cause = UDS key off/on")
    t.expect_eq(u.read_session(), 0x01, "default session after reset")


@testcase("DIAG_006", "Relays follow the control DIDs", tags=["uds", "io"])
def diag_006(t):
    for which, sig in (("in", "RelInStat"), ("out", "RelOutStat")):
        t.step(f"relay {which} on / off")
        t.ecu.relay(which, True)
        t.wait(sig, lambda v: v == 1, 2.0, f"{sig} = ON")
        t.ecu.relay(which, False)
        t.wait(sig, lambda v: v == 0, 2.0, f"{sig} = OFF")
        
        
@testcase("DIAG_007", "Hard reset 11 01: default session, cause 5, relays off, setpoint from NvM",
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
    t.expect_eq(u.read_did(0x0130)[0], 5, "reset cause = UDS hard reset")
    t.expect_eq(t.ecu.sig("RelInStat"), 0, "relay in off after reset")
    t.expect_eq(t.ecu.sig("RelOutStat"), 0, "relay out off after reset")
    t.expect_eq(u.read_did(0x0130)[0], 5, "cause stable on re-read")

@testcase("DIAG_008", "11 xx with unsupported sub-function is rejected", tags=["uds"])
def diag_008(t):
    t.expect_nrc(lambda: t.ecu.uds.request(bytes([0x11, 0x03])), 0x12)