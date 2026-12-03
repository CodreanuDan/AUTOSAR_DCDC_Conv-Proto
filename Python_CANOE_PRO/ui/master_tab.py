"""
Master tab - gateway simulator. Sends the frames the ECU RECEIVES (YAML section Rx_Frame_Table), for example the
master command 0xC0 with setpoint, relay requests, fan mode and fan duty, like the Interactive Generator of CANoe.

One group per frame: a table with one editor per signal, SEND ONCE, a cyclic stream (period in ms) and two error
injections (wrong alive counter, wrong checksum). The "ECU shows" column reads the matching cyclic signal back
(YAML key `feedback`), green = the ECU shows what the master sends, amber = it differs (for example after a UDS write
of the tester, which wins over the master until the master sends a new value).
"""
import time

from PyQt5 import QtWidgets, QtCore

from core.gateway import Gateway, GatewayError
from core.signals import SignalDecoder, short_name
from ui.bzd_tab import BTN_STYLE, GREEN, RED, GREY, AMBER
from ui.panel_tab import CHK_STYLE, chip, set_chip, STALE_S


class FrameBox(QtWidgets.QGroupBox):
    """Editors and controls of one Rx frame."""
    status = QtCore.pyqtSignal(str)

    def __init__(self, gw, frame, decoder, uds, parent=None):
        super().__init__(f"{frame.name}  (0x{frame.header:02X})", parent)
        self.gw, self.frame, self.dec, self.uds = gw, frame, decoder, uds
        self.editors = {}           # full signal name -> widget
        self.fb_items = {}          # full signal name -> table item of the "ECU shows" column
        self.setStyleSheet("QGroupBox { font-weight: bold; color: #cccccc; border: 1px solid #555; border-radius: 4px; margin-top: 10px; }"
                           "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }")
        lay = QtWidgets.QVBoxLayout(self)

        desc = QtWidgets.QLabel(frame.cfg.get("description", ""))
        desc.setStyleSheet("color: #aaaaaa; font-weight: normal;")
        lay.addWidget(desc)

        # --- signal table
        self.table = QtWidgets.QTableWidget(len(frame.signals), 4)
        self.table.setHorizontalHeaderLabels(["Signal", "Value", "Unit", "ECU shows"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        for row, (full, s) in enumerate(frame.signals.items()):
            self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(short_name(full)))
            self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(s.get("unit", "")))
            fb = QtWidgets.QTableWidgetItem("-")
            fb.setTextAlignment(QtCore.Qt.AlignCenter)
            self.table.setItem(row, 3, fb)
            self.fb_items[full] = fb
            self.table.setCellWidget(row, 1, self._make_editor(full, s))
            self.table.setRowHeight(row, 32)
        self.table.setFixedHeight(self.table.horizontalHeader().height() + 32 * len(frame.signals) + 6)
        lay.addWidget(self.table)

        # --- controls
        row = QtWidgets.QHBoxLayout()
        self.btn_send = QtWidgets.QPushButton("SEND ONCE")
        self.btn_send.setStyleSheet(BTN_STYLE)
        self.btn_send.clicked.connect(self.send_once)
        row.addWidget(self.btn_send)

        self.chk_cyc = QtWidgets.QCheckBox("Cyclic")
        self.chk_cyc.setStyleSheet(CHK_STYLE)
        self.chk_cyc.toggled.connect(self.toggle_cyclic)
        row.addWidget(self.chk_cyc)

        self.spin_period = QtWidgets.QSpinBox()
        self.spin_period.setRange(20, 5000)
        self.spin_period.setSingleStep(10)
        self.spin_period.setSuffix(" ms")
        self.spin_period.setValue(int(round(frame.period * 1000)))
        self.spin_period.valueChanged.connect(self.period_changed)
        row.addWidget(self.spin_period)

        self.chk_unlock = QtWidgets.QCheckBox("Unlock limits")
        self.chk_unlock.setStyleSheet(CHK_STYLE)
        self.chk_unlock.setToolTip("Allows values outside min / max of the YAML (for the ECU clamping tests)")
        self.chk_unlock.toggled.connect(self.unlock_changed)
        row.addWidget(self.chk_unlock)
        row.addStretch()

        self.btn_alive = QtWidgets.QPushButton("Alive error")
        self.btn_alive.setStyleSheet(BTN_STYLE)
        self.btn_alive.setToolTip("The next frame skips one alive value -> frame rejected, DTC 0x1A0181")
        self.btn_alive.clicked.connect(self.inject_alive)
        row.addWidget(self.btn_alive)
        self.btn_chk = QtWidgets.QPushButton("Checksum error")
        self.btn_chk.setStyleSheet(BTN_STYLE)
        self.btn_chk.setToolTip("The next frame has a wrong checksum -> DTC 0x1A0182")
        self.btn_chk.clicked.connect(self.inject_checksum)
        row.addWidget(self.btn_chk)

        self.state = chip("STOPPED", GREY)
        row.addWidget(self.state)
        lay.addLayout(row)

    # ------------------------------------------------------------------ editors
    def _make_editor(self, full, s):
        vt = s.get("value_table")
        if vt:
            w = QtWidgets.QComboBox()
            for k, text in vt.items():
                w.addItem(f"{k} - {text}", int(k))
            w.setCurrentIndex(max(0, w.findData(int(self.frame.values[full]))))
            w.currentIndexChanged.connect(lambda _i, f=full, e=w: self.gw.set_signal(f, e.currentData(), force=True))
        else:
            w = QtWidgets.QSpinBox()
            lo, hi = self._limits(s, unlocked=False)
            w.setRange(lo, hi)
            w.setValue(int(self.frame.values[full]))
            w.valueChanged.connect(lambda v, f=full: self.gw.set_signal(f, v, force=True))
        self.editors[full] = w
        return w

    @staticmethod
    def _limits(s, unlocked):
        bits = 1 if "bit" in s else 8 * s.get("size", 1)
        full_hi = (1 << bits) - 1
        if unlocked:
            return 0, full_hi
        return int(s.get("min", 0)), int(min(s.get("max", full_hi), full_hi))

    def unlock_changed(self, on):
        for full, s in self.frame.signals.items():
            w = self.editors[full]
            if isinstance(w, QtWidgets.QSpinBox):
                w.setRange(*self._limits(s, on))

    # ------------------------------------------------------------------ actions
    def _say(self, text, color=GREY):
        set_chip(self.state, text, color)
        self.status.emit(text)

    def send_once(self):
        try:
            self.gw.send(frame=self.frame.name)
            self._say("SENT" if not self.chk_cyc.isChecked() else self.state.text(), GREEN)
        except GatewayError as e:
            self._say(str(e).upper(), RED)

    def toggle_cyclic(self, on):
        if on:
            self.gw.start(frame=self.frame.name, period=self.spin_period.value() / 1000.0)
            self._say(f"STREAMING {self.spin_period.value()} ms", GREEN)
        else:
            self.gw.stop()
            self._say("STOPPED", GREY)

    def period_changed(self, _v):
        if self.chk_cyc.isChecked():
            self.toggle_cyclic(True)

    def inject_alive(self):
        self.gw.inject_alive_error()
        if not self.chk_cyc.isChecked():
            self.send_once()
        self._say("ALIVE ERROR queued", AMBER)

    def inject_checksum(self):
        try:
            self.gw.inject_checksum_error()
        except GatewayError as e:
            self._say(str(e), RED)
            return
        if not self.chk_cyc.isChecked():
            self.send_once()
        self._say("CHECKSUM ERROR queued", AMBER)

    def stream_ended(self):
        """The stream thread stopped by itself (transmit error, port closed)."""
        if self.chk_cyc.isChecked() and not self.gw.running:
            self.chk_cyc.blockSignals(True)
            self.chk_cyc.setChecked(False)
            self.chk_cyc.blockSignals(False)
            self._say("NOT CONNECTED", RED)

    # ------------------------------------------------------------------ "ECU shows"
    def refresh_feedback(self):
        now = time.monotonic()
        for full, s in self.frame.signals.items():
            item = self.fb_items[full]
            fb = s.get("feedback")
            if not fb:
                item.setText("n/a")
                continue
            try:
                header, sig = self.dec.find(fb)
                f = self.uds.last_frame(header)
                if f is None or now - f[0] > STALE_S:
                    item.setText("-")
                    item.setForeground(QtCore.Qt.gray)
                    continue
                val = self.dec.decode_signal(f[1], sig)
                item.setText(self.dec.value_text(sig["name"], val))
                want = self.gw.get(full)
                same = abs(val - want) < 0.5
                item.setForeground(QtCore.Qt.green if same else QtCore.Qt.yellow)
            except KeyError:
                item.setText("?")


class MasterTab(QtWidgets.QWidget):
    def __init__(self, config, uds, parent=None):
        super().__init__(parent)
        outer = QtWidgets.QVBoxLayout(self)
        rx = config.get("rx_frames") or []
        self.boxes = []
        if not rx:
            msg = QtWidgets.QLabel("No Rx_Frame_Table in the configuration file.")
            msg.setStyleSheet("color: #ffaa33;")
            outer.addWidget(msg)
            outer.addStretch()
            return

        self.uds = uds
        self.gw = Gateway(uds, rx)
        dec = SignalDecoder(config["frames"], config.get("hw_consts"))

        title = QtWidgets.QLabel("Master / gateway simulator: frames received by the ECU")
        title.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 15px;")
        outer.addWidget(title)
        hint = QtWidgets.QLabel("The ECU applies a signal only when its value changes. A UDS write of the tester stays "
                                "until the master sends a new value. In the extended session the frame is checked but not applied.")
        hint.setStyleSheet("color: #aaaaaa;")
        hint.setWordWrap(True)
        outer.addWidget(hint)

        for frame in self.gw.frames.values():
            box = FrameBox(self.gw, frame, dec, uds)
            self.boxes.append(box)
            outer.addWidget(box)
        outer.addStretch()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)

    def _tick(self):
        for b in self.boxes:
            b.refresh_feedback()
            b.stream_ended()

    def stop_all(self):
        """Stops every cyclic stream (the ECU then sees the master timeout)."""
        if self.boxes:
            self.gw.stop()
            for b in self.boxes:
                b.chk_cyc.blockSignals(True)
                b.chk_cyc.setChecked(False)
                b.chk_cyc.blockSignals(False)
                set_chip(b.state, "STOPPED", GREY)