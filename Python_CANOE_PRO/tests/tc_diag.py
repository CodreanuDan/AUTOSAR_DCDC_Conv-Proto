"""Diagnostic basics: sessions, NRCs, write gating, relays."""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: DcDc_SwTest_DIAG_001
# *TC_Name: [DcDc][Diag][001]DcmSf_SesCtrl_Switch_Between_Default_and_Extended_Session
# *TC_Function:
# *
#-------------------------------------------------------------------------------------
#
@testcase("001_DcDc_SwTest_DIAG_001",
          "[DcDc][SW][Diag][001]DcmSf_SesCtrl_Switch_Between_Default_and_Extended_Session",
          tags=["DIAG","UDS", "DcmSf","SessionCtrl"],
          req="SW-DCM-001")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_001_DcmSf_SesCtrl_Switch_Between_Default_and_Extended_Session(t):
    
    #---------------------------------------------------------------------------------
    # OBJECT CREATION
    #
    uds = t.ecu.uds     # UdsClient: raw UDS (request, read_did, write_did, sessions, reset, routines)
    ecu = t.ecu         # Ecu helper: signals, setpoint, relays, DTCs, override
    #
    #---------------------------------------------------------------------------------
    
    #---------------------------------------------------------------------------------
    # TEST PRE CONDITIONS
    #
    t.step("PreCond 1: Turn KL.15 ON, wait 5 sec. for EcuM_Init.")
    uds.ensure_kl15_ON(timeout=3.0)
    sleep(5)
    t.step("PreCond 1.1: Check KL.15 State")
    t.wait("Kl15State", lambda v: v == 1, 2.0,
           "Com Frame: Header 0xA4 shows 'SG_actInfo_1_Kl15State_' payload[3]: 0x01 (ON)")
    t.wait("EcuMState", lambda v: v == 1, 2.0,
           "Com Frame: Header 0xA4 shows 'SG_actInfo_1_EcuMState_' payload[5]: 0x01 (RUN)")
    
    
    t.step("PreCond 2: Clear Fault Memory")
    ecu.clear_dtcs()
    t.step("PreCond 2.1: Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, "Fault Memory is Empty", detail=str(dtcs))
    
    #---------------------------------------------------------------------------------
    # TEST STEPS
    #
    t.step("STEP 1: Check Active Diagnositc Session, Expected Session: DEFAULT Session (0x01)")
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    t.expect_eq(t.ecu.wait_for("Session", lambda v: v == 1, 2.0), 1,
                "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    t.step("STEP 2: Switch to EXTENED Session, send diagnositic request 0x10 0x03")
    uds.extended_session()
    t.expect_eq(uds.read_session(), 0x03, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x03]")
    t.wait("Session", lambda v: v == 3, 2.0, 
           "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x03")
    
    t.step("STEP 3: Switch to DEFAULT Session, send diagnositic request 0x10 0x01")
    uds.default_session()
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    t.wait("Session", lambda v: v == 1, 2.0, 
            "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    #---------------------------------------------------------------------------------
    # TEST POST CONDITIONS
    #
    t.step("PostCond 1: Clear Fault Memory")
    ecu.clear_dtcs()
    sleep(1)
    t.step("PostCond 1.1: Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, "Fault Memory is Empty", detail=str(dtcs))
    
    t.step("PostCond 2: Turn KL.15 OFF, wait 10 sec. for BusSleep")
    uds.ensure_kl15_OFF(timeout=3.0)
    ecu.keep_kl15_off = True          # cleanup() must not switch KL15 on again
    sleep(10)
    
    t.step("PostCond 2.1: Check BusSleep")
    t.wait("Kl15State", lambda v: v == 0, 2.0,
           "Com Frame: Header 0xA4 shows 'SG_actInfo_1_Kl15State_' payload[3]: 0x00 (OFF)")
    t.wait("EcuMState", lambda v: v == 3, 2.0,
           "Com Frame: Header 0xA4 shows 'SG_actInfo_1_EcuMState_' payload[5]: 0x03 (PRESLEEP)")
    #
    #---------------------------------------------------------------------------------
#
#--------------------------------------------------------------------------------<END>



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
    u = t.ecu
    u.extended_session()
    t.expect_eq(u.read_session(), 0x03, "extended before reset")
    t.step("11 02")
    u.ecu_reset()
    u.wait_after_reset()
    t.ecu.uds.ensure_kl15()
    t.expect_eq(u.read_did(0x0130, 1)[0], 4, "reset cause = UDS key off/on")
    t.expect_eq(u.read_session(), 0x01, "default session after reset")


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