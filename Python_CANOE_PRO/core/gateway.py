"""
Master / gateway simulator: builds and sends the frames the ECU RECEIVES (YAML section Rx_Frame_Table),
for example the master command 0xC0 (setpoint, relays, fan). The ECU does not answer these frames.

    gw = Gateway(uds, config["rx_frames"])
    gw.start(Setpoint_V=12, RelayIn=1, RelayOut=1)     # cyclic, every period_ms of the frame (100 ms)
    gw.set(Setpoint_V=14)                              # changes the value in the running stream
    gw.send(FanMode=1, FanDuty=60)                     # one frame now
    gw.inject_alive_error()                            # next frame carries a wrong alive counter
    gw.inject_checksum_error()                         # next frame carries a wrong checksum
    gw.stop()                                          # silence -> master timeout in the ECU

Signal names: full ("SG_cmdInfo_1_Setpoint_V_") or short ("Setpoint_V").
The alive counter and the checksum are filled in here; the frame is sent through uds._send(payload), which
adds the terminator and (normally) the checksum. A wrong checksum needs uds.send_raw(frame12).
"""
import threading
import time

from core.signals import short_name


class GatewayError(Exception):
    pass


class RxFrame:
    """One frame of Rx_Frame_Table with its current signal values and its alive counter."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.header = int(cfg["header_hex"], 16)
        self.name = cfg["name"]
        self.period = float(cfg.get("period_ms", 100)) / 1000.0
        alive = cfg.get("alive") or {}
        self.alive_off = alive.get("byte_offset")
        self.alive_mod = int(alive.get("modulo", 16))
        self.signals = {s["name"]: s for s in cfg["signals"]}
        self.values = {n: s.get("default", 0) for n, s in self.signals.items()}
        self.next_alive = 0

    def find(self, name):
        if name in self.signals:
            return self.signals[name]
        for full, s in self.signals.items():
            if short_name(full) == name:
                return s
        return None

    def payload(self, alive_step=1):
        """The 10 payload bytes (header .. alive). alive_step 2 skips one counter value (alive error)."""
        p = bytearray(10)
        p[0] = self.header
        for name, s in self.signals.items():
            v = int(round(self.values[name]))
            off, size = s["byte_offset"], s.get("size", 1)
            if "bit" in s:
                p[off] = (p[off] & ~(1 << s["bit"]) & 0xFF) | ((v & 1) << s["bit"])
            else:
                v &= (1 << (8 * size)) - 1
                p[off:off + size] = v.to_bytes(size, "big")
        if self.alive_off is not None:
            p[self.alive_off] = self.next_alive % self.alive_mod
            self.next_alive = (self.next_alive + alive_step) % self.alive_mod
        return bytes(p)


class Gateway:
    def __init__(self, uds, rx_frames, log=None):
        self.uds = uds
        self._log = log or (lambda *_: None)
        self.frames = {f["name"]: RxFrame(f) for f in rx_frames}
        if not self.frames:
            raise GatewayError("no Rx_Frame_Table in the configuration")
        self._lock = threading.RLock()          # values, counters and the error injection
        self._alive_err = 0
        self._chk_err = 0
        self._thread = None
        self._stop = threading.Event()
        self.last_payload = None

    # ------------------------------------------------------------------ values
    def _frame_of(self, name):
        for f in self.frames.values():
            s = f.find(name)
            if s is not None:
                return f, s
        raise KeyError(f"unknown Rx signal '{name}'")

    def set_signal(self, name, value, force=False):
        """Sets one signal. A value outside min / max of the YAML raises ValueError, unless force=True."""
        f, s = self._frame_of(name)
        lo, hi = s.get("min"), s.get("max")
        if not force and ((lo is not None and value < lo) or (hi is not None and value > hi)):
            raise ValueError(f"{s['name']} = {value} is outside {lo} .. {hi} (force=True sends it anyway)")
        with self._lock:
            f.values[s["name"]] = value

    def set(self, **signals):
        """gw.set(Setpoint_V=14, RelayIn=1). Names are the short signal names."""
        for k, v in signals.items():
            self.set_signal(k, v)

    def get(self, name):
        f, s = self._frame_of(name)
        with self._lock:
            return f.values[s["name"]]

    # ------------------------------------------------------------------ error injection
    def inject_alive_error(self, count=1):
        """The next count frames skip one alive value (the ECU sees counter + 2)."""
        with self._lock:
            self._alive_err = int(count)

    def inject_checksum_error(self, count=1):
        """The next count frames carry a wrong checksum (needs uds.send_raw)."""
        if getattr(self.uds, "send_raw", None) is None:
            raise GatewayError("the transport has no send_raw(): a wrong checksum cannot be sent")
        with self._lock:
            self._chk_err = int(count)

    # ------------------------------------------------------------------ sending
    def _send_frame(self, f):
        with self._lock:
            step = 2 if self._alive_err > 0 else 1
            if self._alive_err > 0:
                self._alive_err -= 1
            payload = f.payload(step)
            bad_chk = self._chk_err > 0
            if bad_chk:
                self._chk_err -= 1
            self.last_payload = payload
        if bad_chk:
            frame = bytearray(payload) + bytes(2)
            frame[10] = (sum(payload) + 1) & 0xFF          # one more than the correct sum
            frame[11] = 0x0D
            ok = self.uds.send_raw(bytes(frame))
        else:
            ok = self.uds._send(payload)
        if not ok:
            raise GatewayError("not connected")

    def send(self, frame=None, **signals):
        """Sends one frame now (the first frame of the table, or the named one). Optional new values first."""
        self.set(**signals)
        f = self.frames[frame] if frame else next(iter(self.frames.values()))
        self._send_frame(f)

    # ------------------------------------------------------------------ cyclic
    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, frame=None, period=None, **signals):
        """Starts the cyclic stream (period in seconds, default period_ms of the frame)."""
        self.stop()
        self.set(**signals)
        f = self.frames[frame] if frame else next(iter(self.frames.values()))
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(f, period or f.period), daemon=True)
        self._thread.start()

    def _run(self, f, period):
        nxt = time.monotonic()
        while not self._stop.is_set():
            try:
                self._send_frame(f)
            except Exception as e:
                self._log(f"gateway stream stopped: {e}")
                return
            nxt += period
            self._stop.wait(max(0.0, nxt - time.monotonic()))

    def stop(self):
        """Ends the stream. The ECU sees the master going silent (timeout after 500 ms)."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None