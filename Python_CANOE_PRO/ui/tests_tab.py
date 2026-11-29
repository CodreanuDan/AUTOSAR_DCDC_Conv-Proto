"""
Tests tab: runs the automated test suite (tests/*.py) against the connected ECU using the shared UdsClient.

The worker thread holds the UdsClient lock for the whole run, so the Panel / Coding buttons answer "busy" meanwhile.
Every run is saved as HTML + JSON in test_automation/reports/ next to main.py.
"""
import os
import subprocess
import sys
import threading
import time

from PyQt5 import QtWidgets, QtCore, QtGui

from core.test_env import Ecu
from core.test_framework import Runner, load_tests, PASS, FAIL, ERROR, SKIP, ABORT
from core.test_report import save, summary, REPORT_DIR
from ui.bzd_tab import BTN_STYLE, GREEN, RED, GREY, AMBER

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # folder that contains main.py
STATUS_COLOR = {PASS: GREEN, FAIL: RED, ERROR: RED, SKIP: GREY, ABORT: AMBER, "RUNNING": AMBER, "": GREY}
KIND_COLOR = {"pass": GREEN, "fail": RED, "error": RED, "step": "#569cd6", "info": GREY, "trace": "#777777"}
CHK_STYLE = ("QCheckBox { color: #cccccc; spacing: 8px; } QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #888; background: #2d2d2d; }"
             " QCheckBox::indicator:checked { background: #4EC9B0; border: 1px solid #4EC9B0; }")
COL_RUN, COL_ID, COL_TITLE, COL_TAGS, COL_RESULT, COL_TIME = range(6)


class TestsTab(QtWidgets.QWidget):
    ev_start = QtCore.pyqtSignal(str)
    ev_done = QtCore.pyqtSignal(object)
    run_finished = QtCore.pyqtSignal(object, str)

    def __init__(self, config, uds, panel=None, parent=None):
        super().__init__(parent)
        # for live update in the console 
        self.ev_entry = QtCore.pyqtSignal(str)
        self._running_id = ""
        self.ev_entry.connect(self._on_entry)
        #---------------------------------------
        self.config, self.uds, self.panel = config, uds, panel
        self.cases = []
        self.results = {}                 # test id -> TestResult
        self._runner = None
        self._thread = None
        self._report = ""
        self._t0 = 0.0
        self._build_ui()
        self.ev_start.connect(self._on_start)
        self.ev_done.connect(self._on_done)
        self.run_finished.connect(self._on_finished)
        self.reload_tests()

    # ================================================================== UI
    def _btn(self, text, slot, tip=""):
        b = QtWidgets.QPushButton(text)
        b.setStyleSheet(BTN_STYLE)
        b.setToolTip(tip)
        b.clicked.connect(slot)
        return b

    def _build_ui(self):
        root = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_run = self._btn("Run selected", self.run_selected, "Runs the ticked tests one after the other")
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_abort = self._btn("Abort", self.abort, "Stops after the running test")
        self.btn_abort.setEnabled(False)
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_all = self._btn("Select all", lambda: self._tick_all(True))
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_none = self._btn("Select none", lambda: self._tick_all(False))
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_failed = self._btn("Select failed", self._tick_failed)
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_reload = self._btn("Reload tests", self.reload_tests, "Re-imports tests/*.py (after editing a test)")
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_report = self._btn("Open report", self.open_report)
        self.btn_report.setEnabled(False)
        #---------------------------------------------------------------------------------------------------------------------
        self.btn_folder = self._btn("Reports folder", self.open_folder)
        #---------------------------------------------------------------------------------------------------------------------
        self.chk_save = QtWidgets.QCheckBox("SAVE REPORT")
        self.chk_save.setChecked(False)                      # True = save by default
        self.chk_save.setToolTip("Checked: an HTML + JSON report is written after the run")
        self.chk_save.setStyleSheet(
            "QCheckBox { color: #ffb300; font-weight: 900; font-size: 14px; spacing: 10px;"
            "  padding: 6px 14px; border: 2px solid #ffb300; border-radius: 4px; background: #3a2f00; }"
            "QCheckBox::indicator { width: 20px; height: 20px; border: 2px solid #ffb300; background: #1e1e1e; }"
            "QCheckBox::indicator:checked { background: #ffb300; }"
            "QCheckBox:checked { color: #111111; background: #ffb300; }"
            "QCheckBox:checked::indicator { border: 2px solid #111111; background: #111111; }")
        #---------------------------------------------------------------------------------------------------------------------
        
        for b in (self.btn_run, self.btn_abort, self.btn_all, self.btn_none, self.btn_failed, self.btn_reload, self.chk_save):
            top.addWidget(b)
        top.addStretch(1)
        top.addWidget(self.btn_report)
        top.addWidget(self.btn_folder)
        root.addLayout(top)

        flt = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel("Filter")
        lbl.setStyleSheet("color: #cccccc;")
        self.ed_filter = QtWidgets.QLineEdit()
        self.ed_filter.setPlaceholderText("id, title or tag  (e.g. routine, dtc, OVR_SAF)")
        self.ed_filter.setStyleSheet("background: #2d2d2d; color: white; padding: 4px;")
        self.ed_filter.textChanged.connect(self._apply_filter)
        self.chk_slow = QtWidgets.QCheckBox("hide slow tests")
        self.chk_slow.setStyleSheet(CHK_STYLE)
        self.chk_slow.toggled.connect(self._apply_filter)
        lbl2 = QtWidgets.QLabel("Limits")
        lbl2.setStyleSheet("color: #cccccc;")
        self.ed_limits = QtWidgets.QLineEdit()
        self.ed_limits.setPlaceholderText("optional, e.g. vin_ov=16 vin_uv=9 iin_oc=8")
        self.ed_limits.setStyleSheet("background: #2d2d2d; color: white; padding: 4px;")
        flt.addWidget(lbl)
        flt.addWidget(self.ed_filter, 2)
        flt.addWidget(self.chk_slow)
        flt.addSpacing(20)
        flt.addWidget(lbl2)
        flt.addWidget(self.ed_limits, 2)
        root.addLayout(flt)

        split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.table = QtWidgets.QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Run", "ID", "Title", "Tags", "Result", "Time"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(COL_TITLE, QtWidgets.QHeaderView.Stretch)
        for c, w in ((COL_RUN, 46), (COL_ID, 190), (COL_TAGS, 220), (COL_RESULT, 90), (COL_TIME, 70)):
            self.table.setColumnWidth(c, w)
        self.table.setStyleSheet("QTableWidget { background: #1e1e1e; color: #dddddd; gridline-color: #333; }"
                                 "QHeaderView::section { background: #2d2d2d; color: #dddddd; padding: 4px; border: 1px solid #333; }"
                                 "QTableWidget::item:selected { background: #264f78; }")
        self.table.itemSelectionChanged.connect(self._show_selected)
        split.addWidget(self.table)

        self.detail = QtWidgets.QTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setStyleSheet("background: #141414; color: #cccccc; font-family: Consolas, monospace; font-size: 12px;")
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        root.addWidget(split, 1)

        bottom = QtWidgets.QHBoxLayout()
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.setStyleSheet("QProgressBar { background: #2d2d2d; color: white; border: 1px solid #444; text-align: center; }"
                               "QProgressBar::chunk { background: #4EC9B0; }")
        self.lbl_sum = QtWidgets.QLabel("no run yet")
        self.lbl_sum.setStyleSheet("color: #cccccc; font-weight: bold; padding: 0 12px;")
        self.chip = QtWidgets.QLabel("-")
        self._chip("-", GREY)
        bottom.addWidget(self.bar, 2)
        bottom.addWidget(self.lbl_sum, 3)
        bottom.addWidget(self.chip)
        root.addLayout(bottom)

    def _chip(self, text, color):
        self.chip.setText(text)
        self.chip.setAlignment(QtCore.Qt.AlignCenter)
        self.chip.setMinimumWidth(110)
        self.chip.setStyleSheet(f"background-color: #1e1e1e; color: {color}; border: 1px solid {color}; border-radius: 4px; "
                                "padding: 3px 8px; font-weight: bold; font-size: 13px;")

    # ================================================================== test list
    def reload_tests(self):
        if self._thread and self._thread.is_alive():
            return
        for name in [m for m in sys.modules if m == "tests" or m.startswith("tests.")]:
            del sys.modules[name]                  # pick up edited test files
        from core import test_framework
        test_framework.REGISTRY.clear()
        try:
            self.cases = load_tests("tests")
        except Exception as e:                     # noqa: BLE001
            self.cases = []
            self.detail.setPlainText(f"Cannot load tests/: {e}")
        self.results.clear()
        self.table.setRowCount(0)
        for c in self.cases:
            r = self.table.rowCount()
            self.table.insertRow(r)
            chk = QtWidgets.QTableWidgetItem()
            chk.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
            chk.setCheckState(QtCore.Qt.Unchecked)
            self.table.setItem(r, COL_RUN, chk)
            for col, text in ((COL_ID, c.id), (COL_TITLE, c.title), (COL_TAGS, ", ".join(c.tags))):
                self.table.setItem(r, col, QtWidgets.QTableWidgetItem(text))
            self.table.setItem(r, COL_RESULT, QtWidgets.QTableWidgetItem(""))
            self.table.setItem(r, COL_TIME, QtWidgets.QTableWidgetItem(""))
        self._apply_filter()
        self.lbl_sum.setText(f"{len(self.cases)} tests loaded")

    def _row_of(self, tid):
        for r in range(self.table.rowCount()):
            if self.table.item(r, COL_ID).text() == tid:
                return r
        return -1

    def _apply_filter(self):
        txt = self.ed_filter.text().strip().lower()
        for r, c in enumerate(self.cases):
            hay = f"{c.id} {c.title} {' '.join(c.tags)}".lower()
            hide = (bool(txt) and txt not in hay) or (self.chk_slow.isChecked() and "slow" in c.tags)
            self.table.setRowHidden(r, hide)

    def _tick_all(self, on):
        for r in range(self.table.rowCount()):
            if not self.table.isRowHidden(r):
                self.table.item(r, COL_RUN).setCheckState(QtCore.Qt.Checked if on else QtCore.Qt.Unchecked)

    def _tick_failed(self):
        for r, c in enumerate(self.cases):
            res = self.results.get(c.id)
            bad = res is not None and res.status in (FAIL, ERROR)
            self.table.item(r, COL_RUN).setCheckState(QtCore.Qt.Checked if bad else QtCore.Qt.Unchecked)

    def _set_result(self, tid, text, color, secs=None):
        r = self._row_of(tid)
        if r < 0:
            return
        it = self.table.item(r, COL_RESULT)
        it.setText(text)
        it.setForeground(QtGui.QBrush(QtGui.QColor(color)))
        f = it.font()
        f.setBold(True)
        it.setFont(f)
        if secs is not None:
            self.table.item(r, COL_TIME).setText(f"{secs:.1f} s")

    # ================================================================== run
    def _parse_limits(self):
        out = {}
        for tok in self.ed_limits.text().replace(",", " ").split():
            if "=" in tok:
                k, v = tok.split("=", 1)
                out[k.strip()] = float(v)
        return out

    def run_selected(self):
        if self._thread and self._thread.is_alive():
            return
        chosen = [c for r, c in enumerate(self.cases)
                  if self.table.item(r, COL_RUN).checkState() == QtCore.Qt.Checked and not self.table.isRowHidden(r)]
        if not chosen:
            self.lbl_sum.setText("nothing selected")
            return
        try:
            limits = self._parse_limits()
        except ValueError:
            self.lbl_sum.setText("limits: use key=value, e.g. vin_ov=16")
            return
        # f = self.uds.last_frame(0xA8)
        # if f is None or time.monotonic() - f[0] > 2.0:
        #     self.lbl_sum.setText("no cyclic data from the ECU - connect first and switch cyclic data on")
        #     return
        if self.panel is not None:
            self.panel.stim.stop(release=False)          # the panel must not stream a stimulus during the tests
        self.results.clear()
        for c in self.cases:
            self._set_result(c.id, "", GREY, None)
            r = self._row_of(c.id)
            self.table.item(r, COL_TIME).setText("")
        self.bar.setRange(0, len(chosen))
        self.bar.setValue(0)
        self.btn_run.setEnabled(False)
        self.btn_reload.setEnabled(False)
        self.btn_abort.setEnabled(True)
        self.btn_report.setEnabled(False)
        self._chip("RUNNING", AMBER)
        self._t0 = time.time()
        ecu = Ecu(self.uds, self.config)
        self._runner = Runner(ecu, limits, self._runner_event)
        self._thread = threading.Thread(target=self._work, args=(chosen, ecu), daemon=True)
        self._thread.start()

    # def _runner_event(self, kind, case, res):
    #     (self.ev_start if kind == "start" else self.ev_done).emit(case.id if kind == "start" else res)
    
    def _runner_event(self, kind, case, res):
        if kind == "start":
            self.results[case.id] = res            # the detail pane reads the entries while the test runs
            self.ev_start.emit(case.id)
        elif kind == "entry":
            self.ev_entry.emit(case.id)
        else:
            self.ev_done.emit(res)

    def _work(self, chosen, ecu):
        results, err = [], ""
        with self.uds.lock:                               # one operation at a time on the UART
            try:
                results = self._runner.run(chosen)
            except Exception as e:                        # noqa: BLE001
                err = f"{type(e).__name__}: {e}"
            finally:
                try:
                    ecu.cleanup()
                except Exception:                         # noqa: BLE001
                    pass
        self.run_finished.emit(results, err)

    def abort(self):
        if self._runner:
            self._runner.abort.set()
            self.btn_abort.setEnabled(False)
            self.lbl_sum.setText("aborting after the running test ...")

    def _on_start(self, tid):
        self._running_id = tid
        self._set_result(tid, "RUNNING", AMBER)
        r = self._row_of(tid)
        if r >= 0:
            self.table.scrollToItem(self.table.item(r, COL_ID))
            self.table.selectRow(r)                # the console follows the running test

    def _on_entry(self, tid):
        sel = self.table.selectedItems()
        if sel and self.table.item(sel[0].row(), COL_ID).text() == tid:
            self._show_selected()
            sb = self.detail.verticalScrollBar()
            sb.setValue(sb.maximum())              # stay at the newest line

    def _on_done(self, res):
        self._running_id = ""
        self.results[res.case.id] = res
        self._set_result(res.case.id, res.status, STATUS_COLOR.get(res.status, GREY), res.duration)
        self.bar.setValue(self.bar.value() + 1)
        sel = self.table.selectedItems()
        if sel and self.table.item(sel[0].row(), COL_ID).text() == res.case.id:
            self._show_selected()

    def _on_finished(self, results, err):
        self.btn_run.setEnabled(True)
        self.btn_reload.setEnabled(True)
        self.btn_abort.setEnabled(False)
        if err:
            self.lbl_sum.setText("run stopped: " + err)
            self._chip("ERROR", RED)
            return
        done = [r for r in results if r.status != ABORT]
        if not done:
            self._chip("ABORTED", AMBER)
            return
        s = summary(results)
        ok = s[FAIL] == 0 and s[ERROR] == 0 and s[ABORT] == 0
        self.lbl_sum.setText(f"{len(done)} run: {s[PASS]} passed, {s[FAIL]} failed, {s[ERROR]} errors, {s[SKIP]} without checks"
                             f"  -  {time.time() - self._t0:.0f} s")
        self._chip("PASSED" if ok else "FAILED", GREEN if ok else RED)
        try:
            if not self.chk_save.isChecked():
                self.lbl_sum.setText(self.lbl_sum.text() + "  -  report not saved (SAVE REPORT is off)")
                return
            try:
                self._report = save(done, APP_DIR, self.config.get("project_name", ""), self._t0,
                                    {"Port": f"{self.config.get('com_port', '')} @ {self.config.get('baudrate', '')}"})
                self.btn_report.setEnabled(True)
                self.lbl_sum.setText(self.lbl_sum.text() + "  -  report saved")
            except Exception as e:                            # noqa: BLE001
                self.lbl_sum.setText(self.lbl_sum.text() + f"  -  report NOT saved: {e}")
        except Exception as e:                            # noqa: BLE001
            self.lbl_sum.setText(self.lbl_sum.text() + f"  -  report NOT saved: {e}")

    # ================================================================== details / report
    def _show_selected(self):
        sel = self.table.selectedItems()
        if not sel:
            return
        tid = self.table.item(sel[0].row(), COL_ID).text()
        res = self.results.get(tid)
        case = next((c for c in self.cases if c.id == tid), None)
        if res is None:
            self.detail.setHtml(f"<b style='color:#4EC9B0'>{tid}</b> &ndash; {case.title if case else ''}<br><span style='color:#888'>not run yet</span>")
            return
        import html
        running = (tid == self._running_id)
        status = "RUNNING" if running else res.status
        color = AMBER if running else STATUS_COLOR[res.status]
        lines = [f"<b style='color:#4EC9B0'>{tid}</b> &ndash; {html.escape(res.case.title)}  "
                 f"<b style='color:{color}'>[{status}]</b>"]
        for t, kind, text in list(res.entries):
            body = html.escape(text).replace("\n", "<br>")
            lines.append(f"<span style='color:#666'>{t:6.2f}</span> <span style='color:{KIND_COLOR.get(kind, GREY)}'>"
                         f"{'' if kind == 'trace' else '<b>' + {'pass': 'PASS', 'fail': 'FAIL', 'error': 'ERROR', 'step': '&rarr;', 'info': 'i'}[kind] + '</b> '}{body}</span>")
        self.detail.setHtml("<br>".join(lines))

    def open_report(self):
        if self._report and os.path.exists(self._report):
            self._open(self._report)

    def open_folder(self):
        d = os.path.join(APP_DIR, REPORT_DIR)
        os.makedirs(d, exist_ok=True)
        self._open(d)

    def _open(self, path):
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as e:                            # noqa: BLE001
            self.lbl_sum.setText(f"cannot open: {e}")