"""
Small test framework for the ECU: registry, context with checks, runner, results.

    @testcase("DIAG_001", "Session switching", tags=["uds"], req="REQ-DIAG-01")
    def diag_001(t):
        t.step("10 03")
        t.ecu.uds.extended_session()
        t.expect_eq(t.ecu.uds.read_session(), 3, "active session")

A failed check is recorded and the test goes on; t.require(...) stops the test at once. An exception that is
not a failed check (timeout, negative response that was not expected ...) ends the test with status ERROR.

Overview
    testcase(...)        decorator that registers a test function
    TestCase             one registered test (id, title, function, tags, requirement)
    TestResult           outcome of one run: status, report entries, duration
    Context (= "t")      what a test function receives: step / info / checks / waits / read_did / limit
    load_tests / select  import the tests package, filter by id / title / tag
    Runner               runs the selected tests one after another and reports events to the GUI
"""
import importlib
import pkgutil
import threading
import time
import traceback

from core.uds_client import UdsNegative

# Status values of a test result
PASS, FAIL, ERROR, SKIP, ABORT = "PASS", "FAIL", "ERROR", "SKIP", "ABORTED"

# Every @testcase appends its TestCase here when the test module is imported
REGISTRY = []


class StopTest(Exception):
    """Raised by require() after a failed check. Ends the running test without an ERROR (status stays FAIL)."""


def testcase(tid, title, tags=(), req="", needs_hw=True):
    """
    Decorator that registers a test function.

    tid       unique test id, shown in the table and the report, matched by run_tests.py -k
    title     readable title (also matched by -k)
    tags      list of tags, case-sensitive, used by --tag and the Tests tab filter. "slow" is special: hidden by
              "hide slow tests" and skipped by --skip-slow
    req       requirement reference shown in the report, e.g. "SW-DCM-001"
    needs_hw  reserved, not used yet

    The decorated function gets one argument, the Context (usually called t).
    """
    def deco(fn):
        REGISTRY.append(TestCase(tid, title, fn, tuple(tags), req))
        return fn
    return deco


class TestCase:
    """One registered test: id, title, the function to call, its tags and its requirement reference."""
    __test__ = False                 # keeps pytest from collecting this class

    def __init__(self, tid, title, fn, tags=(), req=""):
        self.id, self.title, self.fn, self.tags, self.req = tid, title, fn, tags, req


class TestResult:
    """
    Outcome of one test run.

    status    PASS / FAIL / ERROR / SKIP / ABORTED
    entries   list of (seconds since test start, kind, text), kind = step / pass / fail / info / error / trace
    duration  seconds, set by the Runner
    error     text of the exception when the status is ERROR
    """
    __test__ = False

    def __init__(self, case):
        self.case, self.status = case, PASS
        self.entries = []            # (time offset, kind, text) with kind step / pass / fail / info / error
        self.duration = 0.0
        self.error = ""

    def count(self, kind):
        """Number of entries of this kind (e.g. count("pass") = number of passed checks)."""
        return sum(1 for e in self.entries if e[1] == kind)


class Context:
    """
    The object a test function receives (usually named t).

    t.ecu           Ecu helper (signals, setpoint, relays, DTCs, override); t.ecu.uds is the raw UdsClient
    t.step / info   text lines in the report
    t.check ...     checks, each one writes a PASS or FAIL line
    t.wait          waits for a cyclic signal and records the result
    t.read_did      22 request with the response written to the report
    t.limit         value that can be overridden from the command line / the Limits field
    """

    def __init__(self, ecu, result, limits=None, on_entry=None):
        """
        ecu       Ecu helper object
        result    TestResult this context writes into
        limits    dict of limit overrides (see limit())
        on_entry  optional callback without arguments, called after every new entry (live view in the Tests tab)
        """
        self.ecu, self.result, self.limits = ecu, result, dict(limits or {})
        self._on_entry = on_entry
        self._t0 = time.monotonic()

    def _add(self, kind, text):
        """Appends (time since start, kind, text) to the result and notifies the live view."""
        self.result.entries.append((round(time.monotonic() - self._t0, 2), kind, text))
        if self._on_entry:
            self._on_entry()

    # ------------------------------------------------------------------ report text
    def step(self, text):
        """Section header in the report (arrow line). Use it to name every precondition / step / postcondition."""
        self._add("step", text)

    def info(self, text):
        """Free note in the report. It is not a check and does not count as a pass."""
        self._add("info", text)

    # ------------------------------------------------------------------ checks
    def check(self, condition, text, detail=""):
        """
        Basic check: writes a PASS line when condition is true, a FAIL line otherwise (the test goes on).
        text    what is checked, shown in the report
        detail  extra information shown in brackets after the text
        Returns True / False.
        """
        self._add("pass" if condition else "fail", f"{text}" + (f"  ({detail})" if detail else ""))
        if not condition:
            self.result.status = FAIL
        return bool(condition)

    def require(self, condition, text, detail=""):
        """Like check(), but a failure also stops the test at once (use it when the next steps make no sense)."""
        if not self.check(condition, text, detail):
            raise StopTest()

    def expect_eq(self, actual, expected, what, detail=""):
        """Check actual == expected. The report shows both values. detail is appended after the values."""
        return self.check(actual == expected, what, f"expected {expected!r}, got {actual!r}" + (f" - {detail}" if detail else ""))

    def expect_near(self, actual, expected, tol, what):
        """Check abs(actual - expected) <= tol (measured values, e.g. voltage 12 V +/- 0.5 V)."""
        return self.check(abs(actual - expected) <= tol, what, f"expected {expected:.3g} +/- {tol:g}, got {actual:.3g}")

    def expect_range(self, actual, lo, hi, what):
        """Check lo <= actual <= hi."""
        return self.check(lo <= actual <= hi, what, f"expected {lo:g} .. {hi:g}, got {actual:.3g}")

    def expect_nrc(self, fn, nrc, what):
        """
        fn must be answered with the negative response code nrc.
        fn is a function without arguments that sends the request, e.g. lambda: uds.session(0x02).
        FAIL when the ECU answers with another NRC or answers positively.
        """
        try:
            fn()
        except UdsNegative as e:
            return self.check(e.nrc == nrc, what, f"expected NRC 0x{nrc:02X}, got 0x{e.nrc:02X}")
        return self.check(False, what, f"expected NRC 0x{nrc:02X}, but the ECU answered positively")

    # ------------------------------------------------------------------ UDS request with report line
    def send_and_check_raw_hex_request(self, payload, expect, what, timeout=0.8):
        """
        Sends a raw UDS request and compares the answer with the expected bytes.
        payload  request bytes, e.g. [0x19, 0x01, 0xFF]
        expect   expected response start, e.g. [0x62, 0xF1, 0x86, 0x01] or a negative [0x7F, 0x19, 0x12]
        PASS when the response starts with the expected bytes.
        """
        payload, expect = list(payload), list(expect)
        req_txt = " ".join(f"{b:02X}" for b in payload)
        exp_txt = " ".join(f"{b:02X}" for b in expect)
        try:
            pkt = self.ecu.uds.request(payload, timeout=timeout)
            got = list(pkt[:len(expect)])
        except UdsNegative as e:
            got = [0x7F, e.sid, e.nrc]
        got_txt = " ".join(f"{b:02X}" for b in got)
        return self.check(got == expect, f"{what} [{req_txt}]", f"expected {exp_txt}, got {got_txt}")
    
    # ------------------------------------------------------------------ UDS read with report line
    def read_did(self, did, size, name=""):
        """
        22 <did>: sends the request and writes the positive response into the report
        ("Request: 22 F1 87 (name) -> Pos.Resp [62 F1 87 ...]").
        did   data identifier, e.g. 0xF187
        size  number of data bytes the DID holds
        name  readable name for the report
        Returns the data bytes (without 62 and the DID), or None after a negative response (recorded as FAIL).
        Multi-byte values are little-endian: int.from_bytes(data, "little").
        """
        req = bytes([0x22, did >> 8, did & 0xFF])
        req_s = " ".join(f"{b:02X}" for b in req)
        try:
            pkt = self.ecu.uds.request(req, match=lambda p, r=req: p[1] == r[1] and p[2] == r[2])
        except UdsNegative as e:
            self.check(False, f"Request: {req_s} ({name}) -> Pos.Resp expected", f"NRC 0x{e.nrc:02X}")
            return None
        resp = bytes(pkt[:3 + size])
        self.check(resp[0] == 0x62, f"Request: {req_s} ({name}) -> Pos.Resp [{resp.hex(' ').upper()}]")
        return resp[3:]
    
    # ------------------------------------------------------------------ UDS write with report line
    def write_did(self, did, data, name="", nrc=None):
        """
        2E <did> <data>: sends the write request and writes request and response into the report.
        did    data identifier, e.g. 0x0102
        data   int (one byte), or bytes / list of ints
        name   readable name for the report
        nrc    None  = a positive response (6E) is expected
               value = the ECU must answer with exactly this negative response code (e.g. 0x7F, 0x31, 0x22)
        Returns the bytes after "6E <did>" of a positive response (what the ECU echoes, may be empty), or None after
        a negative response.
        """
        payload = bytes([data]) if isinstance(data, int) else bytes(data)
        req = bytes([0x2E, did >> 8, did & 0xFF]) + payload
        req_s = " ".join(f"{b:02X}" for b in req)
        try:
            pkt = self.ecu.uds.request(req, match=lambda p, r=req: p[1] == r[1] and p[2] == r[2])
        except UdsNegative as e:
            if nrc is None:
                self.check(False, f"Request: {req_s} ({name}) -> Pos.Resp expected", f"NRC 0x{e.nrc:02X}")
            else:
                self.check(e.nrc == nrc, f"Request: {req_s} ({name}) -> Neg.Resp [7F 2E {nrc:02X}]",
                           f"expected NRC 0x{nrc:02X}, got 0x{e.nrc:02X}")
            return None
        if nrc is not None:
            self.check(False, f"Request: {req_s} ({name}) -> Neg.Resp [7F 2E {nrc:02X}]",
                       f"expected NRC 0x{nrc:02X}, but the ECU answered positively")
            return None
        resp = bytes(pkt[:3 + len(payload)])
        self.check(resp[0] == 0x6E, f"Request: {req_s} ({name}) -> Pos.Resp [{resp.hex(' ').upper()}]")
        return resp[3:]
    
    # ------------------------------------------------------------------ waiting for signals
    def wait(self, name, predicate, timeout, what):
        """
        Waits until predicate(value) is true for a cyclic signal, then records PASS; FAIL on timeout.
        name       full signal name from the YAML ("SG_actInfo_1_Kl15State_") or the short name ("Kl15State")
        predicate  function of the value, e.g. lambda v: v == 1
        timeout    seconds
        what       text of the check
        Returns the value, or None on timeout.
        (ecu.wait_for does the same polling but raises on timeout, which ends the test as ERROR.)
        """
        from core.test_env import WaitTimeout
        try:
            v = self.ecu.wait_for(name, predicate, timeout)
            self.check(True, what, f"{name} = {v:g}")
            return v
        except WaitTimeout as e:
            self.check(False, what, str(e))
            return None

    # ------------------------------------------------------------------ limits
    def limit(self, key, default=None):
        """Limit value that the user can override (run_tests.py --limit key=value, Limits field in the Tests tab)."""
        return self.limits.get(key, default)


def load_tests(package="tests"):
    """Imports every module of the package so that their @testcase decorators register the tests. Returns the list of TestCase."""
    pkg = importlib.import_module(package)
    for m in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{package}.{m.name}")
    return list(REGISTRY)


def select(cases, patterns=(), tags=()):
    """
    Filters a list of TestCase.
    patterns  keep tests whose id or title contains one of these texts (not case-sensitive)
    tags      keep tests that have at least one of these tags (case-sensitive)
    Empty patterns / tags do not filter.
    """
    out = []
    for c in cases:
        if patterns and not any(p.lower() in c.id.lower() or p.lower() in c.title.lower() for p in patterns):
            continue
        if tags and not set(tags) & set(c.tags):
            continue
        out.append(c)
    return out


class Runner:
    """Runs test cases one after another. Used by run_tests.py (command line) and the Tests tab (GUI)."""

    def __init__(self, ecu, limits=None, on_event=None):
        """
        ecu       Ecu helper object
        limits    dict of limit overrides passed to every Context
        on_event  callback (kind, case, result): kind = "start" (test begins), "entry" (new report line),
                  "done" (test finished)
        """
        self.ecu, self.limits = ecu, limits or {}
        self.on_event = on_event or (lambda *_: None)      # (kind, case, result) kind: start / entry / done
        self.abort = threading.Event()                     # set() = stop after the running test

    def run(self, cases):
        """
        Runs the cases in order and returns the list of TestResult.
        Per test: keep_kl15_off is cleared, the test function runs, cleanup() always runs afterwards.
        StopTest (failed require) ends the test quietly; any other exception sets the status ERROR and stores the traceback.
        A test without a single passed check becomes SKIP. After abort.set() the remaining tests are ABORTED.
        """
        results = []
        for case in cases:
            res = TestResult(case)
            if self.abort.is_set():
                res.status = ABORT
                results.append(res)
                continue
            self.on_event("start", case, res)
            t0 = time.monotonic()
            ctx = Context(self.ecu, res, self.limits, on_entry=lambda c=case, r=res: self.on_event("entry", c, r))
            try:
                #self.ecu.prepare()
                self.ecu.keep_kl15_off = False
                case.fn(ctx)
            except StopTest:
                pass
            except Exception as e:                      # timeouts, unexpected NRCs, programming errors
                res.status = ERROR
                res.error = f"{type(e).__name__}: {e}"
                ctx._add("error", res.error)
                res.entries.append((round(time.monotonic() - t0, 2), "trace", traceback.format_exc()))
            finally:
                try:
                    self.ecu.cleanup()
                except Exception as e:
                    ctx._add("info", f"cleanup: {e}")
            if res.status == PASS and res.count("pass") == 0:
                res.status = SKIP                       # a test without a single check proves nothing
            res.duration = time.monotonic() - t0
            results.append(res)
            self.on_event("done", case, res)
        return results