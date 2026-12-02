"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: 005_DcDc_SwTest_DIAG_005
# *TC_Name: [DcDc][SW][Diag][005]DcmSf_SID_0x11_EcuReset_EcuReturnsToDefaultSessionAfterReset
# *TC_Function: DcDc_SwTest_DIAG_005_DcmSf_SID_0x11_EcuReset_EcuReturnsToDefaultSessionAfterReset
# *
#-------------------------------------------------------------------------------------
#
@testcase("005_DcDc_SwTest_DIAG_005",
          "[DcDc][SW][Diag][005]DcmSf_SID_0x11_EcuReset_EcuReturnsToDefaultSessionAfterReset",
          tags=["SwT","[Diag|UDS|DcmSf]","SID:0x11"],
          req = "SW-DCM-005")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_005_DcmSf_SID_0x11_EcuReset_EcuReturnsToDefaultSessionAfterReset(t):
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
    t.step("PreCond 1: Turn KL.15 ON, wait 5 sec. for EcuM_Init")
    uds.ensure_kl15_ON(timeout=3.0)
    sleep(5)
    t.step("PreCond 1.1: Check KL.15 State")
    t.wait("SG_actInfo_1_Kl15State_", lambda v: v == 1, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_Kl15State_' payload[3]: 0x01 (ON)")
    t.wait("SG_actInfo_1_EcuMState_", lambda v: v == 1, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_EcuMState_' payload[5]: 0x01 (RUN)")
    
    t.step("PreCond 2.1: Clear Fault Memory")
    ecu.clear_dtcs()
    sleep(1)
    t.step("PreCond 2.2: Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, "Fault Memory is Empty", detail=str(dtcs))
    
    #---------------------------------------------------------------------------------
    # TEST STEPS
    #
    t.step("STEP 1: Check active Diagnostic session, expected session: DEFAULT Session (0x01)")
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    sleep(2) 
    t.expect_eq(t.ecu.wait_for("SG_safetyInfo_1_Session_", lambda v: v == 1, 2.0), 1,
                    "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    t.step("STEP 2.1: Switch to EXTENED Session, send diagnositic request 0x10 0x03")
    uds.extended_session()
    t.expect_eq(uds.read_session(), 0x03, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x03]")
    t.wait("SG_safetyInfo_1_Session_", lambda v: v == 3, 2.0, "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x03")
    
    t.step("STEP 2.2: Send send diagnositic request (0x11 0x02 :UDS key off/on Reset) -> Expect Reset cause 4 (key off/on Reset)")
    uds.ecu_reset()
    sleep(2) 
    uds.ensure_kl15_ON(timeout=5.0)
    uds.wait_after_reset()
    cause = t.read_did(0x0130, 1, "LastResetCause")
    t.require(cause is not None, "Reset cause readable")
    t.expect_eq(cause[0], 4, "reset cause = UDS key off/on Reset")
    
    t.step("STEP 2.3: Check active Diagnostic session, expected session: DEFAULT Session (0x01)")
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    t.expect_eq(t.ecu.wait_for("SG_safetyInfo_1_Session_", lambda v: v == 1, 2.0), 1,
                    "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    
    t.step("STEP 3.1: Switch to EXTENED Session, send diagnositic request 0x10 0x03")
    uds.extended_session()
    t.expect_eq(uds.read_session(), 0x03, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x03]")
    t.wait("SG_safetyInfo_1_Session_", lambda v: v == 3, 2.0, "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x03")
    
    t.step("STEP 3.2: Send send diagnositic request (0x11 0x01 :UDS Hard Reset) -> Expect Reset cause 5 (Hard Reset)")
    uds.hard_reset()
    sleep(10)
    uds.ensure_kl15_ON(timeout=5.0)
    uds.wait_after_reset()
    cause = t.read_did(0x0130, 1, "LastResetCause")
    t.expect_eq(cause[0], 5, "reset cause = UDS Hard Reset")
    
    t.step("STEP 3.3: Check active Diagnostic session, expected session: DEFAULT Session (0x01)")
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    t.expect_eq(t.ecu.wait_for("SG_safetyInfo_1_Session_", lambda v: v == 1, 2.0), 1,
                    "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    #---------------------------------------------------------------------------------
    # TEST POST CONDITIONS
    #
    t.step("PostCond 1.1: Clear Fault Memory")
    ecu.clear_dtcs()
    sleep(1)
    t.step("PostCond 1.2: Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, "Fault Memory is Empty", detail=str(dtcs))
    
    t.step("PostCond 2.1: Turn KL.15 OFF, wait 10 sec. for BusSleep")
    uds.ensure_kl15_OFF(timeout=3.0)
    ecu.keep_kl15_off = True          # cleanup() must not switch KL15 on again
    sleep(10)
    t.step("PostCond 2.2: Check BusSleep")
    t.wait("SG_actInfo_1_Kl15State_", lambda v: v == 0, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_Kl15State_' payload[3]: 0x00 (OFF)")
    t.wait("SG_actInfo_1_EcuMState_", lambda v: v == 3, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_EcuMState_' payload[5]: 0x03 (PRESLEEP)")
#
#--------------------------------------------------------------------------------<END>
