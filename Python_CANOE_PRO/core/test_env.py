"""
ECU facade for automated tests: UDS client + sensor override + signal access, in one object.

    ecu = Ecu(uds, config)                 # uds = UdsClient (GUI) or SerialUdsLink.client (headless)
    ecu.sig("Vin")                         # latest decoded value of a cyclic signal (raises if stale)
    ecu.wait_for("State", lambda v: v == 2, timeout=5)
    ecu.override(vin="gnd")                # sensor override, see core/stimulus.py
    ecu.dtcs()                             # {"0x1A0111": status, ...}
"""
import time

from core.signals import SignalDecoder
from core.stimulus import SensorOverride, BIT, volts_to_counts, amps_to_counts
from core.uds_client import UdsError, UdsNegative, UdsTimeout

DID_SETPOINT, DID_RELAY_IN, DID_RELAY_OUT = 0x0102, 0x0104, 0x0105
DID_PID_DISABLE, DID_KL15, DID_RECOVERY, DID_SAFETY_RESET = 0x0103, 0x0127, 0x012A, 0x012B
DID_OVERRIDE_MASK = 0x012C


class WaitTimeout(UdsError):
    pass


class Ecu:
    def __init__(self, uds, config, log=None):
        self.uds = uds
        self.log = log or (lambda *_: None)
        self.dec = SignalDecoder(config["frames"], config.get("hw_consts"))
        self.stim = SensorOverride(uds, self.log)
        self.dtc_names = {}
        for k, v in (config.get("dtc_table") or {}).items():
            self.dtc_names[k if isinstance(k, str) else f"0x{k:06X}"] = v
        self.keep_kl15_off = False       # a test sets this when it wants to end with KL15 off

    # ------------------------------------------------------------------ signals
    def sig(self, name, max_age=1.0):
        """Latest value of a cyclic signal. Raises UdsTimeout when its frame is older than max_age seconds."""
        header, s = self.dec.find(name)
        f = self.uds.last_frame(header)
        if f is None or time.monotonic() - f[0] > max_age:
            raise UdsTimeout(f"frame 0x{header:02X} ({s['name']}) is not arriving")
        return self.dec.decode_signal(f[1], s)

    def sig_text(self, name):
        header, s = self.dec.find(name)
        return self.dec.value_text(s["name"], self.sig(name))

    def wait_for(self, name, predicate, timeout=5.0, poll=0.05):
        """Polls a signal until predicate(value) is true. Returns the value, raises WaitTimeout with the last one."""
        end, last = time.monotonic() + timeout, None
        while time.monotonic() < end:
            try:
                last = self.sig(name)
                if predicate(last):
                    return last
            except UdsTimeout:
                pass
            time.sleep(poll)
        raise WaitTimeout(f"{name}: condition not reached within {timeout:.1f} s (last value: {last})")

    def collect(self, names, duration, poll=0.05):
        """Samples signals for 'duration' s. Returns {name: [values]}."""
        out = {n: [] for n in names}
        end = time.monotonic() + duration
        while time.monotonic() < end:
            for n in names:
                try:
                    out[n].append(self.sig(n))
                except UdsTimeout:
                    pass
            time.sleep(poll)
        return out

    # expected decoded readings of an injected physical value (includes the decoder's scaling, so a comparison
    # with the displayed signal is exact even when the YAML constants differ from the firmware)
    def shown_volts(self, volts):
        return self.dec._volt(volts_to_counts(volts))

    def shown_amps(self, amps):
        return self.dec._amps(amps_to_counts(amps))

    # ------------------------------------------------------------------ UDS helpers
    def default_session(self):
        self.uds.default_session()

    def ext_session(self):
        if self.uds.read_session() != 0x03:
            self.uds.extended_session()

    def write(self, did, value):
        """2E <did> <value> for control DIDs (the echo is not enforced)."""
        data = value if isinstance(value, (bytes, bytearray, list, tuple)) else [value]
        return self.uds.write_did(did, data, check_echo=False)

    def set_setpoint(self, volts):
        self.write(DID_SETPOINT, int(volts))

    def pid(self, enabled):
        """PID controller on / off (2E 01 03, needs the extended session; it is entered if necessary)."""
        self.ext_session()
        self.write(DID_PID_DISABLE, 0 if enabled else 1)

    def relay(self, which, on):
        self.write(DID_RELAY_IN if which == "in" else DID_RELAY_OUT, 1 if on else 0)

    def safety_reset(self):
        self.write(DID_SAFETY_RESET, 1)

    def dtcs(self):
        return self.uds.read_dtcs()

    def clear_dtcs(self):
        self.uds.request(bytes([0x14, 0xFF, 0xFF, 0xFF]))

    # ------------------------------------------------------------------ sensor override
    def override(self, **values):
        """Starts / updates the override. Keys: vin vout iin iout (V, A or 'gnd'/'vbat'/'open'), temp, hum, fuse (1 ok / 0 blown).
        The mask follows the keys; a second call with other keys replaces the mask."""
        mask = 0
        for k in values:
            mask |= BIT[k]
        self.stim.start(mask, **values)

    def release_override(self):
        self.stim.stop(release=True)

    # ------------------------------------------------------------------ state handling around tests
    def prepare(self):
        """Known start state: default session, KL15 on, no override, no safety latch, setpoint 12 V, PID on."""
        self.stim.stop(release=False)
        self.default_session()
        self.uds.ensure_kl15_ON()
        self.recover()
        self.set_setpoint(12)
        self.relay("in", True); self.relay("out", True)   # known baseline: reset leaves the relays OFF

    def recover(self, timeout=6.0):
        """Releases the override, resets a safety shutdown and waits for the safety state OK. Never raises."""
        try:
            self.stim.stop(release=False)
            if self.uds.read_session() != 0x01:
                self.default_session()            # 10 01 also releases the override in the ECU
            if not self.keep_kl15_off:
                self.write(DID_KL15, 1)
        except UdsError as e:
            self.log(f"recover: {e}")
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if self.sig("State") == 0 and self.sig("Active") == 0:
                    return True
                self.safety_reset()
            except (UdsError, KeyError) as e:
                self.log(f"recover: {e}")
            time.sleep(0.4)
        return False

    def cleanup(self):
        """After a test: override off, PID on again, default session. Never raises."""
        try:
            self.stim.stop(release=False)
            self.ext_session()
            self.write(DID_PID_DISABLE, 0)
            self.write(DID_OVERRIDE_MASK, 0)
            self.default_session()
            self.recover()
        except UdsError as e:
            self.log(f"cleanup: {e}")