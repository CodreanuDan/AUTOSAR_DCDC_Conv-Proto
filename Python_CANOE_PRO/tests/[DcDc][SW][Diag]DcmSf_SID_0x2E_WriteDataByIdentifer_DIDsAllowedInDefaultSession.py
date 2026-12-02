"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: 004_DcDc_SwTest_DIAG_004
# *TC_Name: [DcDc][SW][Diag][004]DcmSf_SID_0x2E_WriteDataByIdentifer_DIDsAllowedInDefaultSession
# *TC_Function: DcDc_SwTest_DIAG_004_DcmSf_SID_0x2E_WriteDataByIdentifer_DIDsAllowedInDefaultSession
# *
#-------------------------------------------------------------------------------------
#
@testcase("004_DcDc_SwTest_DIAG_004",
          "[DcDc][SW][Diag][004]DcmSf_SID_0x2E_WriteDataByIdentifer_InDefaultSession",
          tags=["SwT","[Diag|UDS|DcmSf]","SID:0x2E"],
          req="SW-DCM-004")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_004_DcmSf_SID_0x2E_WriteDataByIdentifer_DIDsAllowedInDefaultSession(t):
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
    
    #****************************************************************************************************************************************
    t.info("DEFAULT Session: VoutSet is available to write")
    # Legend: (DID, Stored Data Size, DID Name)
    did, size, name = (0x0102, 1, "VoutSet")
    t.info(f"Try to write DID: {did:04X}, {name} with another value than the current one (DID data + 1), Expected to PASS")
    
    t.step(f"STEP 2.1: Read DID: {did:04X}, {name}, send Hex Request 0x22 {did:04X}, expected positive response 0x62 <0x{did:04X}> <Data>")
    # Format request: [<SID> <DID_Hi> <DID_Lo>]
    rdid_hex_req = bytes([0x22, did >> 8, did & 0xFF])
    try:
        pkt = uds.request(rdid_hex_req, match=lambda p, r=rdid_hex_req: p[1] == r[1] and p[2] == r[2])
        # Format response: [<0x62> <did hi> <did lo> <data...>]
        resp = pkt[:3 + size] 
        hexs = " ".join(f"{b:02X}" for b in resp)     
        t.check(resp[0] == 0x62, f"Request: {' '.join(f'{b:02X}' for b in rdid_hex_req)} ({name}) -> Pos.Resp [{hexs}]")
        data = resp[3:]
        value = data[0]
        t.info(f"DID <{did:04X}> data: {int(value)}")
    except UdsNegative as e:
        t.check(False, f"Request: 22 {did:04X} ({name}) answered in default session", f"NRC 0x{e.nrc:02X}")
    
    t.step(f"STEP 2.2: Write DID: {did:04X}, {name}, send Hex Request 0x2E {did:04X}, with payload {value + 1} expected positive response 0x6E <0x{did:04X}> <Data>")
    try:
        ecu.set_setpoint(value + 1)
        resp = t.check(True, f"SID 0x2E for DID:{did:04X}, is working in DEFAULT Session")
    except UdsNegative as e:
        t.check(False, "SID 0x2E for DID:{did:04X}, is not working in DEFAULT Session", f"NRC 0x{e.nrc:02X}")
    val_set = t.read_did(did, size, name)
    t.require(val_set is not None, "DID readable after the write")
    t.expect_eq(val_set[0], value + 1, f"DID <{did:04X}> holds the written value")
        
    t.step(f"STEP 2.3: Write DID: {did:04X}, {name}, send Hex Request 0x2E {did:04X}, with original payload {value} expected positive response 0x6E <0x{did:04X}> <Data>")
    try:
        ecu.set_setpoint(value)
        t.check(True, f"SID 0x2E for DID:{did:04X}, is working in DEFAULT Session")
    except UdsNegative as e:
        t.check(False, "SID 0x2E for DID:{did:04X}, is not working in DEFAULT Session", f"NRC 0x{e.nrc:02X}")
    t.require(val_set is not None, "DID readable after the write")
    t.expect_eq(val_set[0], value + 1, f"DID <{did:04X}> holds the written value")
    
    #****************************************************************************************************************************************
    t.info("DEFAULT Session: PidCtDsbl is gated to write")
    # Legend: (DID, Stored Data Size, DID Name)
    did, size, name = (0x0103, 1, "PidCtDsbl")
    t.info(f"Try to write DID: {did:04X}, {name} with value 1 (current 0), Expected to FAIL")
    
    t.step(f"STEP 3.1: Read DID: {did:04X}, {name}, send Hex Request 0x22 {did:04X}, expected positive response 0x62 <0x{did:04X}> <Data>")
    value = t.read_did(did, size, name)
    t.info(f"DID <{did:04X}> data: {value}")
    t.expect_eq(int(value[0]), 0, f"DID <{did:04X}> holds the written value")
    
    t.step(f"STEP 3.2: Write DID: {did:04X}, {name}, send Hex Request 0x2E {did:04X}, with payload 1 expected negative response 0x7F <0x{did:04X}> NRC:7F (Service Not Supported In Active Session)")
    t.expect_nrc(lambda: ecu.write(DID_PID_DISABLE, 1), 0x7F, "Hex Request 0x2E {did:04X} with payload 1 in default session -> NRC:7F (Service Not Supported In Active Session)")
   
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