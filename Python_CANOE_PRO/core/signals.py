"""
Headless decoder for the cyclic frames (the same scaling as core/serial_thread.py, without Qt).

Signals can be addressed by the full YAML name ("SG_cnvData_1_Vin_V_") or by a short name ("Vin_V", "Vin"):
the short name is the part after "SG_<frame>_<n>_" without trailing underscores; a prefix that is followed
by "_" is accepted when it is unique ("Vin" -> "Vin_V"). An ambiguous name raises KeyError with the candidates.
"""
import re
import struct

_PREFIX = re.compile(r"^SG_[A-Za-z0-9]+?_\d+_(.*)$")


def short_name(full):
    m = _PREFIX.match(full)
    return (m.group(1) if m else full).rstrip("_")


class SignalDecoder:
    def __init__(self, frames, hw=None):
        self.hw = dict(hw or {})
        self.frames = {int(f["header_hex"], 16): f for f in frames}
        self.by_full, self.by_short = {}, {}
        for h, f in self.frames.items():
            for s in f["signals"]:
                self.by_full[s["name"]] = (h, s)
                self.by_short.setdefault(short_name(s["name"]), []).append((h, s))

    # --- lookup
    def find(self, name):
        """Returns (header, signal dict) for a full or short signal name."""
        if name in self.by_full:
            return self.by_full[name]
        key = name.rstrip("_")
        hits = self.by_short.get(key)
        if hits is None:
            hits = [x for k, v in self.by_short.items() if k.startswith(key + "_") for x in v]
        if not hits:
            raise KeyError(f"unknown signal '{name}'")
        if len(hits) > 1:
            raise KeyError(f"signal '{name}' is ambiguous: " + ", ".join(s["name"] for _h, s in hits))
        return hits[0]

    # --- scaling
    def _volt(self, raw):
        return (raw / self.hw.get("adc_max_count", 1023.0) * self.hw.get("adc_vref", 5.0)) / self.hw.get("vdiv_ratio", 1.0)

    def _amps(self, raw):
        v = raw / self.hw.get("adc_max_count", 1023.0) * self.hw.get("adc_vref", 5.0)
        return (v - self.hw.get("acs712_zero_v", 0.0)) / self.hw.get("acs712_mv_per_a", 1.0)

    def decode_signal(self, packet, sig):
        off, size, sc = sig["byte_offset"], sig["size"], sig.get("scaling", "direct")
        val = packet[off] if size == 1 else struct.unpack("<H", bytes(packet[off:off + 2]))[0] if size == 2 else 0
        if sc == "raw_to_current":
            return self._amps(val)
        if sc == "raw_to_voltage":
            return self._volt(val)
        if sc == "pid_output_scale":
            return val / 10.0
        if sc.startswith("pwm_duty"):
            freq = struct.unpack("<H", bytes(packet[6:8]))[0] if packet[0] == 0xA2 else 5000
            top = 16000000.0 / freq if freq > 0 else 3200.0
            return (val / top) * 100.0 * 8
        if sc == "div100":
            return val / 100.0
        if sc == "int16_div100":
            return (val - 0x10000 if val >= 0x8000 else val) / 100.0
        return float(val)

    def decode(self, packet):
        """{full signal name: value} of one packet, or None for an unknown header."""
        f = self.frames.get(packet[0])
        if f is None:
            return None
        return {s["name"]: self.decode_signal(packet, s) for s in f["signals"]}

    def value_text(self, full_name, value):
        vt = self.by_full[full_name][1].get("value_table")
        return vt.get(int(value), str(int(value))) if vt else f"{value:g}"