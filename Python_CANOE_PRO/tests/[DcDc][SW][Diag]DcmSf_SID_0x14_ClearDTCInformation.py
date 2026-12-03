"""Diagnostic Tests"""
from core.test_framework import testcase
from core.test_env import DID_PID_DISABLE, DID_SETPOINT
from core.uds_client import UdsNegative
from time import sleep

#------------------------------------------------------------------------------<START>
# *
# *TC_ID: 011_DcDc_SwTest_DIAG_011
# *TC_Name: [DcDc][SW][Diag][011]DcmSf_SID_0x14_ClearDTCInformation
# *TC_Function: DcDc_SwTest_DIAG_011_DcmSf_SID_0x14_ClearDTCInformation
# *
#-------------------------------------------------------------------------------------
#
@testcase("011_DcDc_SwTest_DIAG_011",
          "[DcDc][SW][Diag][011]DcmSf_SID_0x14_ClearDTCInformation",
          tags=["SwT","[Diag|UDS|DcmSf]","SID:0x19"],
          req="SW-DCM-011")
#
#-------------------------------------------------------------------------------------
def DcDc_SwTest_DIAG_011_DcmSf_SID_0x14_ClearDTCInformation(t):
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
    
    #*********************************************************************************
    #ADDITINAL PRECONDITIONS
    t.info("PreCond 3: Ensure Relays are turned off, if not shut relys OFF")
    
    INPUT_RELAY = {
        "name":"in",
        "state":False,
        "signal":"SG_actInfo_1_RelInStat__"
    }
    OUTPUT_RELAY = {
        "name":"out",
        "state":False,
        "signal":"SG_actInfo_1_RelInStat__"
    }
    
    ecu.relay(INPUT_RELAY["name"], INPUT_RELAY["state"])
    ecu.relay(OUTPUT_RELAY["name"], OUTPUT_RELAY["state"])
    t.wait(INPUT_RELAY["signal"], lambda v: v == 0, 2.0, f"{INPUT_RELAY['signal']} = OFF")
    t.wait(OUTPUT_RELAY["signal"], lambda v: v == 0, 2.0, f"{OUTPUT_RELAY['signal']} = OFF")
    #*********************************************************************************
    
    #---------------------------------------------------------------------------------
    # TEST STEPS
    #
    t.step("STEP 1: Check active Diagnostic session, expected session: DEFAULT Session (0x01)")
    t.expect_eq(uds.read_session(), 0x01, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x01]")
    t.expect_eq(t.ecu.wait_for("SG_safetyInfo_1_Session_", lambda v: v == 1, 2.0), 1,
                    "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x01")
    
    
    t.step("STEP 2: Switch to EXTENED Session, send diagnositic request 0x10 0x03")
    uds.extended_session()
    t.expect_eq(uds.read_session(), 0x03, "Read DID:F186 [0x22 0xF1 0x86] -> Exp.Pos.Resp [0x62 0xF1 0x86 0x03]")
    t.wait("SG_safetyInfo_1_Session_", lambda v: v == 3, 2.0, 
           "Com Frame: BO_safeInfo_1_ (Header 0xA8) shows 'SG_safetyInfo_1_Session_' payload[6]: 0x03")
    

    t.step(f"STEP 3: Overwrite current input voltage with value 8V (<9V), Exp. result: DTC 0x1A0174: P1A74, Vin_UNDERVOLTAGE, status byte 2- ACTIVE is triggerd & present in Fault memory")
    vin = ecu.sig("SG_cnvData_1_Vin_V_")
    t.info(f"Vin= {vin}V")
    t.info(f"Apply overide, wait 3s for the overide to be applied")
    ecu.override(vin=8.0)
    t.wait("SG_actInfo_1_OverrideMask_", lambda v: v == 1, 2.0, "override active")
    sleep(3)
    vin = ecu.sig("SG_cnvData_1_Vin_V_")
    t.info(f"Vin= {vin}V")
    t.info(f"Wait 5s for DTC 0x1A0174 to qualify")
    sleep(5)
    dtcs = ecu.dtcs()
    t.check("0x1A0174" in dtcs, "DTC 0x1A0174 is present in the fault memory", detail=str(dtcs))
    t.expect_eq(len(dtcs), 1, f"Service 0x19 Returns expected data: {dtcs}, No other DTC is stored", detail=str(dtcs))
    t.expect_eq(dtcs.get("0x1A0174"), 2, "DTC 0x1A0174 status is CONFIRMED (0x02)")
    
    t.step(f"STEP 5: Clear Fault Memory (14 FF FF FF), Exp. result: DTC 0x1A0174: P1A74, Vin_UNDERVOLTAGE, status byte 2- ACTIVE is triggerd & present in Fault memory")
    request = [0x14, 0xFF, 0xFF, 0xFF]
    response = [0x54]
    t.info(f"Send HEX request {request} (ClearDTCInformation) , Exp. result Positive Response ({response})")
    t.send_and_check_raw_hex_request(payload=request, expect=response, what="ClearDTCInformation is answered positively")
    sleep(1)
    t.info("Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, f"Service 0x19 Returns expected data: {dtcs}, No DTC is stored", detail=str(dtcs))
    
    t.step(f"STEP 4: Release overide, Exp. result: DTC 0x1A0174: P1A74, Vin_UNDERVOLTAGE, status byte 1- PASSIVE is present in fault memory")
    ecu.stim.stop(release=False)
    t.wait("SG_actInfo_1_OverrideMask_", lambda v: v == 0, 2.0, "ECU released the sensors on its own")
    t.info(f"Wait 5s for DTC 0x1A0174 to change status")
    sleep(5)
    dtcs = ecu.dtcs()
    t.check("0x1A0174" in dtcs, "DTC 0x1A0174 is present in the fault memory", detail=str(dtcs))
    t.expect_eq(len(dtcs), 1, f"Service 0x19 Returns expected data: {dtcs}, No other DTC is stored", detail=str(dtcs))
    t.expect_eq(dtcs.get("0x1A0174"), 1, "DTC 0x1A0174 status is PASSIVE (0x01)")
    
    t.step(f"STEP 5: Clear Fault Memory (14 FF FF FF), Exp. result: DTC 0x1A0174: P1A74, Vin_UNDERVOLTAGE, is not present in fault memory")
    request = [0x14, 0xFF, 0xFF, 0xFF]
    response = [0x54]
    t.info(f"Send HEX request {request} (ClearDTCInformation) , Exp. result Positive Response ({response})")
    t.send_and_check_raw_hex_request(payload=request, expect=response, what="ClearDTCInformation is answered positively")

    sleep(1)
    t.info("Check Fault Memory")
    dtcs = ecu.dtcs()
    t.expect_eq(len(dtcs), 0, f"Service 0x19 Returns expected data: {dtcs}, No DTC is stored", detail=str(dtcs))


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