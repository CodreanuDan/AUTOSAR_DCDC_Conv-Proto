"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: 009_DcDc_SwTest_DIAG_009_PositiveNegativeResponse
# *TC_Name: [DcDc][SW][Diag][009]DcmSf_SID_0x19_ReadDTCInformation_PositiveNegativeResponse
# *TC_Function: DcDc_SwTest_DIAG_009_DcmSf_SID_0x19_ReadDTCInformation_PositiveNegativeResponse
# *
#-------------------------------------------------------------------------------------
#
@testcase("009_DcDc_SwTest_DIAG_009",
          "[DcDc][SW][Diag][009]DcmSf_SID_0x19_ReadDTCInformation_PositiveNegativeResponse",
          tags=["SwT","[Diag|UDS|DcmSf]","SID:0x19"],
          req="SW-DCM-009")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_009_DcmSf_SID_0x19_ReadDTCInformation_PositiveNegativeResponse(t):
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
    t.expect_eq(t.ecu.wait_for("SG_safetyInfo_1_Session_", lambda v: v == 1, 2.0), 1,
                    "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    t.step(f"STEP 2: Check Fault Memory (19 02 FF), Exp. result Positive Response (59 02 00)")
    request = [0x19, 0x02, 0xFF]
    response = [0x59, 0x02, 0x00]
    t.send_and_check_raw_hex_request(payload=request, expect=response, what="Read DTC by status mask is answered positively")

    t.step(f"STEP 3: Check Fault Memory with wrong request (19 01 FF), Exp. result Negative Response (7F 19 12) - NRC 0x12 (Sub-Function Not Supported)")
    request = [0x19, 0x01, 0xFF]
    response = [0x7F, 0x19, 0x12]
    t.send_and_check_raw_hex_request(payload=request, expect=response, what="Wrong sub-function is rejected")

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
    # sleep(10)
    t.step("PostCond 2.2: Check BusSleep")
    t.wait("SG_actInfo_1_Kl15State_", lambda v: v == 0, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_Kl15State_' payload[3]: 0x00 (OFF)")
    t.wait("SG_actInfo_1_EcuMState_", lambda v: v == 3, 2.0,
           "Com Frame: BO_actInfo__1_ (Header 0xA4) shows 'SG_actInfo_1_EcuMState_' payload[5]: 0x03 (PRESLEEP)")
#
#--------------------------------------------------------------------------------<END>