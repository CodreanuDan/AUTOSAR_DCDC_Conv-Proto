"""Fake ECU that follows the firmware rules (sessions, gating, routines, override, safety, DEM). Used to test the framework."""
import struct
import threading
import time

EXT_ONLY = {0x0103, 0x012C}
CONTROL = {0x0102, 0x0104, 0x0105, 0x0127, 0x012A, 0x012B}


def pkt(*payload):
    b = bytearray(12)
    b[:len(payload)] = bytes(payload)
    b[10] = sum(b[:10]) & 0xFF
    b[11] = 0x0D
    return bytes(b)


def v2c(v):  return max(0, min(1023, round(v / 12.0 / 5.0 * 1023)))
def a2c(a):  return max(0, min(1023, round((a * 0.066 + 2.5) / 5.0 * 1023)))
def c2v(c):  return c / 1023 * 5.0 * 12.0
def c2a(c):  return (c / 1023 * 5.0 - 2.5) / 0.066


class FakeEcu:
    DEBOUNCE = 0.6

    def __init__(self, client_getter):
        self.client = None
        self.session, self.kl15, self.pid_off, self.setpoint = 1, 0, 0, 12
        self.rel_in = self.rel_out = 0
        self.mask, self.mask_t = 0, 0.0
        self.ovr = {"vin": 0, "vout": 0, "iin": 0, "iout": 0, "temp": 0, "hum": 0, "fuse": 1}
        self.real = {"vin": v2c(12.0), "vout": v2c(12.0), "iin": a2c(0.4), "iout": a2c(0.4), "temp": 2500, "hum": 4000, "fuse": 1}
        self.state, self.latched, self.cond_t = 0, 0, {}
        self.active = 0
        self.dtc = {}
        self.dtc_t = {}
        self.rt = {}                 # rid -> [status, step]
        self.rt_active, self.rt_tick = 0, 0.0
        self.duty_a = self.duty_b = 98.0
        self.silent_until = 0.0
        self.alive = 0
        self._run = True
        self.lock = threading.RLock()
        threading.Thread(target=self._loop, daemon=True).start()

    # ---------------------------------------------------------------- effective sensor values
    def eff(self, k):
        return self.ovr[k] if self.mask & {"vin": 1, "vout": 2, "iin": 4, "iout": 8, "temp": 16, "hum": 32, "fuse": 64}[k] else self.real[k]

    def _cycle(self):
        now = time.monotonic()
        with self.lock:
            if self.mask and now - self.mask_t > 0.5:
                self.mask = 0
            vin, vout, iin, iout = (c2v(self.eff("vin")), c2v(self.eff("vout")), c2a(self.eff("iin")), c2a(self.eff("iout")))
            temp = self.eff("temp") / 100.0
            conds = {0x01: abs(iin) > 8.0, 0x02: abs(iout) > 8.0, 0x04: vin > 16.0, 0x08: vin < 9.0,
                     0x10: vout > max(self.setpoint * 1.2, self.setpoint + 3), 0x20: self.eff("fuse") == 0,
                     0x40: temp >= 100.0, 0x80: vin > 24.0}
            act = 0
            for bit, c in conds.items():
                if c:
                    self.cond_t.setdefault(bit, now)
                    if now - self.cond_t[bit] >= self.DEBOUNCE:
                        act |= bit
                else:
                    self.cond_t.pop(bit, None)
            self.active = act
            if act & (0x01 | 0x40 | 0x80):
                self.state, self.latched = 2, self.latched | act
            elif self.state != 2:
                self.state = 1 if act else 0
            # electrical DTCs from the raw counts (DemSf.c)
            for i, k in enumerate(("iin", "vin", "iout", "vout")):
                c = self.eff(k)
                cur = k.startswith("i")
                for code, hit in ((0x1A0100 + i, c == 1023), (0x1A0110 + i, c == 0),
                                  (0x1A0120 + i, (1 <= c < 400) if cur else (810 < c < 1023))):
                    if hit:
                        self.dtc_t.setdefault(code, now)
                        if now - self.dtc_t[code] >= self.DEBOUNCE:
                            self.dtc[code] = 2
                    else:
                        self.dtc_t.pop(code, None)
                        if code in self.dtc:
                            self.dtc[code] = 1
            self._routine(now)

    def _routine(self, now):
        if not self.rt_active:
            return
        rid = self.rt_active
        ok = self.state != 2 and self.pid_off == (rid not in (0x203, 0x204))
        if not ok:
            self._end(3 + 1)
            return
        if now - self.rt_tick >= 0.5:
            self.rt_tick = now
            self.rt[rid][1] += 1
            n = 20 if rid in (0x205, 0x206) else 10
            if self.rt[rid][1] >= n:
                self._end(2)
            else:
                self._apply(rid, self.rt[rid][1])

    def _apply(self, rid, step):
        if rid == 0x201:
            self.duty_b = 90.0 - 10 * step if step < 9 else 98.0
        elif rid == 0x202:
            self.duty_a = 90.0 - 10 * step if step < 9 else 98.0
        elif rid == 0x203:
            self.setpoint = self._sp0 + (2 * (step + 1) if step < 9 else 0)
        elif rid == 0x204:
            self.setpoint = self._sp0 - (step + 1 if step < 9 else 0)
        elif rid == 0x205:
            self.rel_in = 1 if step % 2 == 0 else 0
        elif rid == 0x206:
            self.rel_out = 1 if step % 2 == 0 else 0

    def _end(self, status):
        rid = self.rt_active
        self.rt[rid][0] = status
        self.duty_a = self.duty_b = 98.0
        if rid in (0x203, 0x204):
            self.setpoint = self._sp0
        if rid in (0x205, 0x206):
            self.rel_in, self.rel_out = self._rl0
        self.rt_active = 0

    # ---------------------------------------------------------------- cyclic frames
    def _frames(self):
        self.alive = (self.alive + 1) & 0xFF
        a = self.alive
        top = 16e6 / 250.0
        d = lambda p: int(p / 800.0 * top)
        sp = int(self.setpoint)
        fr = [
            pkt(0xAA, *struct.pack("<HHHH", self.eff("iin"), self.eff("vin"), self.eff("iout"), self.eff("vout")), a),
            pkt(0xA2, *struct.pack("<HH", d(self.duty_a), d(self.duty_b)), 1, *struct.pack("<H", 250), 0, a),
            pkt(0xA3, *struct.pack("<HH", sp, 0), 1, 0, 0, 0, a),
            pkt(0xA4, self.rel_in, self.rel_out, self.kl15, self.kl15, 1 if self.kl15 else 0, 1 if self.eff("fuse") == 0 else 0,
                self.eff("fuse"), self.mask, 0, a),
            pkt(0xA6, *struct.pack("<hH", self.eff("temp"), self.eff("hum")), 100, 0, 1, 1, 0, a),
            pkt(0xA7, 50, 50, 0, 1, 1, 0, 0, 0, a),
            pkt(0xA8, self.state, 0, self.active, self.latched, 0, 0 if self.state == 2 else 1, self.session, (self.rt_active - 0x200) if self.rt_active else 0, a),
        ]
        return fr

    def _loop(self):
        while self._run:
            self._cycle()
            if time.monotonic() >= self.silent_until and self.client is not None:
                for f in self._frames():
                    self.client.feed(f)
            time.sleep(0.05)

    # ---------------------------------------------------------------- requests
    def send(self, payload):
        p = bytes(payload)
        if p[0] in (0xB0, 0xB1):
            with self.lock:
                if self.mask:
                    self.mask_t = time.monotonic()
                    if p[0] == 0xB0:
                        for i, k in enumerate(("vin", "vout", "iin", "iout")):
                            if self.mask & (1 << [0, 1, 2, 3][i]):
                                self.ovr[k] = min(1023, struct.unpack(">H", p[1 + 2 * i:3 + 2 * i])[0])
                    else:
                        if self.mask & 16: self.ovr["temp"] = struct.unpack(">h", p[1:3])[0]
                        if self.mask & 32: self.ovr["hum"] = struct.unpack(">H", p[3:5])[0]
                        if self.mask & 64: self.ovr["fuse"] = 1 if p[5] else 0
            return True
        threading.Thread(target=self._answer, args=(p,), daemon=True).start()
        return True

    def _neg(self, sid, nrc):
        self.client.feed(pkt(0x7F, sid, nrc))

    def _answer(self, p):
        time.sleep(0.02)
        if time.monotonic() < self.silent_until:
            return
        with self.lock:
            sid = p[0]
            if sid == 0x10:
                if p[1] not in (1, 3):
                    return self._neg(sid, 0x12)
                self.session = p[1]
                if p[1] == 1:
                    self.mask = 0
                    if self.rt_active: self._end(4)
                return self.client.feed(pkt(0x50, p[1], 0, 0x32, 1, 0xF4))
            if sid == 0x11:
                self.client.feed(pkt(0x51, 2))
                self.session, self.mask, self.kl15, self.state, self.latched = 1, 0, 0, 0, 0
                self.silent_until = time.monotonic() + 1.0
                return
            if sid == 0x14:
                self.dtc.clear()
                return self.client.feed(pkt(0x54))
            if sid == 0x19:
                items = [(c, s) for c, s in sorted(self.dtc.items()) if s]
                for i in range(0, max(len(items), 1), 2):
                    ch = items[i:i + 2]
                    b = [0xA5]
                    for c, s in ch:
                        b += [(c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF, s]
                    self.client.feed(pkt(*b))
                return
            if sid == 0x22:
                did = (p[1] << 8) | p[2]
                v = {0xF186: self.session, 0x0102: self.setpoint, 0x0103: self.pid_off, 0x012C: self.mask}.get(did, 0)
                return self.client.feed(pkt(0x62, p[1], p[2], v))
            if sid == 0x2E:
                did = (p[1] << 8) | p[2]
                if did in EXT_ONLY and self.session != 3:
                    return self._neg(sid, 0x7F)
                if did not in EXT_ONLY and did not in CONTROL and self.session != 3:
                    return self._neg(sid, 0x7F)
                v = p[3]
                if did == 0x0102: self.setpoint = v
                elif did == 0x0103:
                    self.pid_off = 1 if v else 0
                elif did == 0x0104: self.rel_in = v
                elif did == 0x0105: self.rel_out = v
                elif did == 0x0127: self.kl15 = 1 if v else 0
                elif did == 0x012B:
                    if self.active == 0:
                        self.state, self.latched = 0, 0
                elif did == 0x012C:
                    self.mask = v & 0x7F
                    self.mask_t = time.monotonic()
                    if self.mask:
                        for k in self.ovr:
                            self.ovr[k] = self.real[k]
                return self.client.feed(pkt(0x6E, p[1], p[2], v))
            if sid == 0x31:
                sub, rid = p[1], (p[2] << 8) | p[3]
                if sub not in (1, 2, 3):
                    return self._neg(sid, 0x12)
                if not 0x201 <= rid <= 0x206:
                    return self._neg(sid, 0x31)
                if sub == 1:
                    if self.session != 3:
                        return self._neg(sid, 0x7F)
                    if self.rt_active or self.state == 2 or self.pid_off != (rid not in (0x203, 0x204)):
                        return self._neg(sid, 0x22)
                    self._sp0, self._rl0 = self.setpoint, (self.rel_in, self.rel_out)
                    self.rt[rid] = [1, 0]
                    self.rt_active, self.rt_tick = rid, time.monotonic()
                    self._apply(rid, 0)
                elif sub == 2 and self.rt_active == rid:
                    self._end(3)
                st, step = self.rt.get(rid, [0, 0])
                return self.client.feed(pkt(0x71, sub, p[2], p[3], st, step))
            self._neg(sid, 0x11)