"""Sensor override: injection, release rules, DEM fault codes and safety reactions."""
import time

from core.test_framework import testcase
from core.test_env import DID_OVERRIDE_MASK
from core.uds_client import UdsNegative

# Limits of the safety monitor / coding (see SafetyEvents.h and the coding dataset). Edit here or pass --limit key=value.
LIMITS = {"vin_ov": 16.0, "vin_uv": 9.0, "vin_crit": 24.0, "iin_oc": 8.0, "iout_oc": 8.0, "t_crit": 100.0, "debounce_s": 4.0}

# safety cause bits (A8 "Active" / "Latched")
C_IIN, C_IOUT, C_VIN_OV, C_VIN_UV, C_VOUT_OV, C_FUSE, C_TEMP, C_VIN_CRIT = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80


def lim(t, key):
    return t.limit(key, LIMITS[key])


#@testcase("OVR_001", "Override: mask write needs the extended session", tags=["override", "uds"])
def ovr_001(t):
    t.expect_nrc(lambda: t.ecu.write(DID_OVERRIDE_MASK, 1), 0x7F, "2E 012C in default session -> NRC 0x7F")
    t.expect_eq(t.ecu.uds.read_did(DID_OVERRIDE_MASK, 1)[0], 0, "mask can be read, value 0")


#@testcase("OVR_002", "Override: injected values reach the measurement", tags=["override"])
def ovr_002(t):
    e = t.ecu
    t.step("Vin = 14 V, Iout = 2 A")
    e.override(vin=14.0, iout=2.0)
    t.expect_eq(e.uds.read_did(DID_OVERRIDE_MASK, 1)[0], 0x09, "mask DID reads Vin|Iout")
    t.wait("OverrideMask", lambda v: v == 0x09, 2.0, "frame A4 shows the mask")
    t.wait("Vin", lambda v: abs(v - e.shown_volts(14.0)) < 0.3, 3.0, "Vin follows the injected value")
    t.wait("Iout", lambda v: abs(v - e.shown_amps(2.0)) < 0.3, 3.0, "Iout follows the injected value")
    t.step("change Vin while streaming")
    e.stim.set_values(vin=13.0)
    t.wait("Vin", lambda v: abs(v - e.shown_volts(13.0)) < 0.3, 3.0, "Vin follows the new value")


#@testcase("OVR_003", "Override: released after 500 ms without frames", tags=["override"])
def ovr_003(t):
    e = t.ecu
    e.override(vin=14.0)
    t.wait("OverrideMask", lambda v: v == 1, 2.0, "override active")
    t.step("tester stops streaming (mask stays written)")
    e.stim.stop(release=False)
    t.wait("OverrideMask", lambda v: v == 0, 2.0, "ECU released the sensors on its own")


#@testcase("OVR_004", "Override: released by 10 01 and by mask 0", tags=["override", "session"])
def ovr_004(t):
    e = t.ecu
    e.override(vin=14.0)
    t.wait("OverrideMask", lambda v: v == 1, 2.0, "override active")
    t.step("10 01")
    e.stim.stop(release=False)
    e.default_session()
    t.wait("OverrideMask", lambda v: v == 0, 1.0, "released by the session change")
    t.step("mask 0")
    e.override(vout=12.0)
    t.wait("OverrideMask", lambda v: v == 2, 2.0, "override active again")
    e.release_override()
    t.wait("OverrideMask", lambda v: v == 0, 1.0, "released by mask 0")


# ---- every electrical fault of the DEM table (DemSf.c): sensor, fault -> DTC
_DTC_ROWS = []
for _i, _s in enumerate(("iin", "vin", "iout", "vout")):
    _DTC_ROWS += [(_s, "vbat", 0x1A0100 + _i), (_s, "gnd", 0x1A0110 + _i), (_s, "open", 0x1A0120 + _i)]


def _make_dtc_test(sensor, fault, code):
    tid = f"OVR_DTC_{sensor.upper()}_{fault.upper()}"

    #@testcase(tid, f"{sensor.capitalize()} {fault} -> DTC 0x{code:06X}", tags=["override", "dtc", "slow"])
    def _t(t):
        e = t.ecu
        e.clear_dtcs()
        t.expect_eq(e.dtcs().get(f"0x{code:06X}", 0), 0, "DTC not set before the injection")
        t.step(f"{sensor} = {fault}")
        e.override(**{sensor: fault})
        end, status = time.monotonic() + 10.0, 0
        while time.monotonic() < end and not status:
            status = e.dtcs().get(f"0x{code:06X}", 0)
            time.sleep(0.3)
        t.check(status != 0, f"DTC 0x{code:06X} set", f"status 0x{status:02X}")
        t.step("release")
        e.release_override()
        time.sleep(1.0)
        e.clear_dtcs()
        t.expect_eq(e.dtcs().get(f"0x{code:06X}", 0), 0, "DTC gone after clear + release")
    return _t


for _row in _DTC_ROWS:
    _make_dtc_test(*_row)


def _cause(t, mask, what, timeout=None):
    return t.wait("Active", lambda v: int(v) & mask == mask, timeout or lim(t, "debounce_s") + 2.0, what)


#@testcase("OVR_SAF_001", "Vin overvoltage: DTC-only cause, converter keeps running", tags=["override", "safety"])
def ovr_saf_001(t):
    e = t.ecu
    e.override(vin=lim(t, "vin_ov") + 1.5)
    _cause(t, C_VIN_OV, "cause Vin overvoltage active")
    t.expect_eq(e.sig("State"), 1, "safety state DEGRADED")
    t.expect_eq(e.sig("ConvEn"), 1, "converter still enabled")
    t.step("release")
    e.release_override()
    t.wait("Active", lambda v: int(v) & C_VIN_OV == 0, 5.0, "cause cleared")


#@testcase("OVR_SAF_002", "Vin critical overvoltage: shutdown", tags=["override", "safety"])
def ovr_saf_002(t):
    e = t.ecu
    e.override(vin=lim(t, "vin_crit") + 2.0)
    _cause(t, C_VIN_CRIT, "cause Vin critical active")
    t.wait("State", lambda v: v == 2, 3.0, "safety state SHUTDOWN")
    t.expect_eq(e.sig("ConvEn"), 0, "converter disabled")
    t.check(int(e.sig("Latched")) & C_VIN_CRIT != 0, "cause latched")
    t.step("release + safety reset")
    e.release_override()
    t.check(e.recover(10.0), "safety state back to OK after the reset")
    t.wait("ConvEn", lambda v: v == 1, 3.0, "converter enabled again")


#@testcase("OVR_SAF_003", "Vin undervoltage: DTC-only cause", tags=["override", "safety"])
def ovr_saf_003(t):
    t.ecu.override(vin=lim(t, "vin_uv") - 2.0)
    _cause(t, C_VIN_UV, "cause Vin undervoltage active")
    t.expect_eq(t.ecu.sig("ConvEn"), 1, "converter still enabled")


#@testcase("OVR_SAF_004", "Iin overcurrent: shutdown", tags=["override", "safety"])
def ovr_saf_004(t):
    e = t.ecu
    e.override(iin=lim(t, "iin_oc") + 2.0)
    _cause(t, C_IIN, "cause Iin overcurrent active")
    t.wait("State", lambda v: v == 2, 3.0, "safety state SHUTDOWN")
    t.expect_eq(e.sig("ConvEn"), 0, "converter disabled")


#@testcase("OVR_SAF_005", "Iout overcurrent: DTC-only cause", tags=["override", "safety"])
def ovr_saf_005(t):
    t.ecu.override(iout=lim(t, "iout_oc") + 2.0)
    _cause(t, C_IOUT, "cause Iout overcurrent active")
    t.expect_eq(t.ecu.sig("ConvEn"), 1, "converter still enabled")


#@testcase("OVR_SAF_006", "Vout overvoltage: DTC-only cause", tags=["override", "safety"])
def ovr_saf_006(t):
    e = t.ecu
    e.set_setpoint(12)
    e.override(vout=20.0)
    _cause(t, C_VOUT_OV, "cause Vout overvoltage active")


#@testcase("OVR_SAF_007", "Fuse blown", tags=["override", "safety", "io"])
def ovr_saf_007(t):
    e = t.ecu
    e.override(fuse=0)
    _cause(t, C_FUSE, "cause fuse blown active")
    t.wait("FuseState", lambda v: v == 1, 3.0, "A4 FuseState = BLOWN")


#@testcase("OVR_SAF_008", "Overtemperature critical: shutdown", tags=["override", "safety"])
def ovr_saf_008(t):
    e = t.ecu
    e.override(temp=lim(t, "t_crit") + 5.0)
    t.wait("Temp", lambda v: v > lim(t, "t_crit"), 3.0, "temperature signal follows")
    _cause(t, C_TEMP, "cause overtemperature active")
    t.wait("State", lambda v: v == 2, 3.0, "safety state SHUTDOWN")