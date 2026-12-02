"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: 006_DcDc_SwTest_DIAG_006
# *TC_Name: [DcDc][SW][Diag][006]DcmSf_SID_0x22_ReadDataByIdentifer_PositiveNegativeResponse
# *TC_Function: DcDc_SwTest_DIAG_006_DcmSf_SID_0x22_ReadDataByIdentifer_PositiveNegativeResponse
# *
#-------------------------------------------------------------------------------------
#
@testcase("006_DcDc_SwTest_DIAG_006",
          "[DcDc][SW][Diag][006]DcmSf_SID_0x22_ReadDataByIdentifer_PositiveNegativeResponse",
          tags=["SwT","[Diag|UDS|DcmSf]","SID:0x22"],
          req="SW-DCM-006")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_006_DcmSf_SID_0x22_ReadDataByIdentifer_PositiveNegativeResponse(t):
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
    
    t.step("STEP 2: Try to read DIDs from the 2 categories: READ_WRITE_DID and READ_ONLY_DID:")
    # Legend: (DID, Stored Data Size, DID Name)
    DIDS = ((0x0102, 1, "VoutSet"), (0xF187, 7, "PartNumber"))
    for did, size, name in DIDS:
        # Format request: [<SID> <DID_Hi> <DID_Lo>]
        rdid_hex_req = bytes([0x22, did >> 8, did & 0xFF]) 
        try:
            pkt = uds.request(rdid_hex_req, match=lambda p, r=rdid_hex_req: p[1] == r[1] and p[2] == r[2])
            # Format response: [<0x62> <did hi> <did lo> <data...>]
            resp = pkt[:3 + size] 
            hexs = " ".join(f"{b:02X}" for b in resp)                          
            t.check(resp[0] == 0x62, f"Request: {' '.join(f'{b:02X}' for b in rdid_hex_req)} ({name}) -> Pos.Resp [{hexs}]")
        except UdsNegative as e:
            t.check(False, f"Request: 22 {did:04X} ({name}) answered in default session", f"NRC 0x{e.nrc:02X}")
           
           
    t.step("STEP 3: Try to read a non-existent DID 0xFFFF, expected negative response 0x7F 0x22 0x31 (Request Out Of Range)")
    t.expect_nrc(lambda: uds.read_did(0xFFFF, 1), 0x31, "Request: 22 FF FF (N/A) -> Neg.Resp [7F 22 31]")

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