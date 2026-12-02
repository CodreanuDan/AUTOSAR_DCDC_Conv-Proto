"""
Trace recording and replay of the cyclic ECU frames (Data Analyzer).

    TraceRecorder   keeps the last 1000 frames of every frame type (the same window the graphs show) with a time stamp
    save_trace      writes them to a .dctrace file (JSON text)
    load_trace      reads a .dctrace file
    TracePlayer     plays the frames back with their original timing (speed 0.25x .. 10x) and emits them like the
                    serial reader does, so graphs, Panel, DTC table ... show the recorded session

The file stores the 12-byte raw packets, not the scaled values: the values are decoded again with the current YAML
(hw_consts, scaling), so a corrected vdiv_ratio also corrects old traces.
"""
import collections
import json
import struct
import time

from PyQt5 import QtCore

TRACE_FORMAT = "dcdc-trace"
TRACE_VERSION = 1
MAX_SAMPLES = 1000
TRACE_EXT = ".dctrace"


# ---------------------------------------------------------------------- decoding (same rules as SerialReaderThread.run)
def decode_packet(packet, frames, hw):
    """Returns (frame_name, [values]) for a cyclic packet, None if the header is not in the config."""
    header_hex = f"{packet[0]:02X}"
    frame = next((f for f in frames if f["header_hex"].upper() == header_hex), None)
    if frame is None:
        return None
    vref, max_c, vdiv = hw.get("adc_vref", 1), hw.get("adc_max_count", 1), hw.get("vdiv_ratio", 1)
    mv_a, zero_v = hw.get("acs712_mv_per_a", 1), hw.get("acs712_zero_v", 0)
    values = []
    for sig in frame["signals"]:
        off, size, scaling = sig["byte_offset"], sig["size"], sig["scaling"]
        if size == 1:
            val = packet[off]
        elif size == 2:
            val = struct.unpack('<H', bytes(packet[off:off + 2]))[0]
        else:
            val = 0
        if scaling == "raw_to_current":
            val = ((val / max_c) * vref - zero_v) / mv_a
        elif scaling == "raw_to_voltage":
            val = ((val / max_c) * vref) / vdiv
        elif scaling == "pid_output_scale":
            val = val / 10.0
        elif scaling.startswith("pwm_duty"):
            freq = struct.unpack('<H', bytes(packet[6:8]))[0] if header_hex == "A2" else 5000
            top_val = 16000000.0 / freq if freq > 0 else 3200.0
            val = (val / top_val) * 100.0 * 8
        elif scaling == "div100":
            val = val / 100.0
        elif scaling == "int16_div100":
            if val >= 0x8000:
                val -= 0x10000
            val = val / 100.0
        values.append(float(val))
    return frame["name"], values


# ---------------------------------------------------------------------- recording
class TraceRecorder:
    """Ring buffer per frame type (header byte), each with the last max_samples frames."""

    def __init__(self, max_samples=MAX_SAMPLES):
        self.max_samples = max_samples
        self.active = False
        self._rings = {}
        self._t0 = 0.0

    def start(self):
        self._rings.clear()
        self._t0 = time.monotonic()
        self.active = True

    def stop(self):
        self.active = False

    def add(self, packet):
        if not self.active:
            return
        ring = self._rings.setdefault(packet[0], collections.deque(maxlen=self.max_samples))
        ring.append((time.monotonic() - self._t0, bytes(packet)))

    def frame_count(self):
        return sum(len(r) for r in self._rings.values())

    def frames(self):
        """All recorded frames sorted by time, time re-based to 0 at the first frame: [(seconds, bytes), ...]"""
        merged = sorted((f for r in self._rings.values() for f in r), key=lambda f: f[0])
        if not merged:
            return []
        t0 = merged[0][0]
        return [(t - t0, p) for t, p in merged]


def save_trace(path, frames, project=""):
    doc = {"format": TRACE_FORMAT, "version": TRACE_VERSION, "project": project,
           "created": time.strftime("%Y-%m-%d %H:%M:%S"), "max_samples": MAX_SAMPLES,
           "frames": [[round(t, 3), p.hex(" ").upper()] for t, p in frames]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def load_trace(path):
    """Returns (meta dict, [(seconds, bytes), ...]) or raises ValueError with a readable message."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"cannot read the trace file: {e}")
    if not isinstance(doc, dict) or doc.get("format") != TRACE_FORMAT:
        raise ValueError("not a DC-DC trace file")
    if doc.get("version") != TRACE_VERSION:
        raise ValueError(f"unsupported trace version {doc.get('version')}")
    frames = []
    try:
        for t, hexs in doc["frames"]:
            p = bytes.fromhex(hexs)
            if len(p) != 12:
                raise ValueError("frame with wrong length")
            frames.append((float(t), p))
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"trace file is damaged: {e}")
    frames.sort(key=lambda f: f[0])
    meta = {k: doc.get(k, "") for k in ("project", "created", "max_samples")}
    return meta, frames


# ---------------------------------------------------------------------- playback
class TracePlayer(QtCore.QObject):
    packet_received = QtCore.pyqtSignal(str, list, bytearray)   # same signature as SerialReaderThread.packet_received
    progress = QtCore.pyqtSignal(float, float)                  # position seconds, total seconds
    state_changed = QtCore.pyqtSignal(str)                      # "stopped" / "playing" / "paused" / "finished"
    rewound = QtCore.pyqtSignal()                               # playback starts again from the beginning (graphs should be cleared)

    def __init__(self, config_frames, hw, parent=None):
        super().__init__(parent)
        self._cfg, self._hw = config_frames, hw
        self._frames, self._total = [], 0.0
        self._i, self._pos, self._last, self.speed = 0, 0.0, 0.0, 1.0
        self.state = "stopped"
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)

    def load(self, frames):
        self._timer.stop()
        self._frames = frames
        self._total = frames[-1][0] if frames else 0.0
        self._i, self._pos = 0, 0.0
        self._set_state("stopped")
        self.progress.emit(0.0, self._total)

    def play(self):
        if not self._frames:
            return
        if self.state == "finished" or self._i >= len(self._frames):
            self._i, self._pos = 0, 0.0
        if self._i == 0:
            self.rewound.emit()
        self._last = time.monotonic()
        self._timer.start()
        self._set_state("playing")

    def pause(self):
        if self.state == "playing":
            self._timer.stop()
            self._set_state("paused")

    def stop(self):
        """Back to the start (the next play() clears the graphs and begins again)."""
        self._timer.stop()
        self._i, self._pos = 0, 0.0
        self._set_state("stopped")
        self.progress.emit(0.0, self._total)

    def set_speed(self, speed):
        self.speed = float(speed)

    def _set_state(self, state):
        self.state = state
        self.state_changed.emit(state)

    def _tick(self):
        now = time.monotonic()
        self._pos += (now - self._last) * self.speed
        self._last = now
        n = len(self._frames)
        while self._i < n and self._frames[self._i][0] <= self._pos:
            packet = self._frames[self._i][1]
            self._i += 1
            decoded = decode_packet(packet, self._cfg, self._hw)
            if decoded:
                self.packet_received.emit(decoded[0], decoded[1], bytearray(packet))
        self.progress.emit(min(self._pos, self._total), self._total)
        if self._i >= n:
            self._timer.stop()
            self._set_state("finished")