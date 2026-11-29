"""
Small test framework for the ECU: registry, context with checks, runner, results.

    @testcase("DIAG_001", "Session switching", tags=["uds"], req="REQ-DIAG-01")
    def diag_001(t):
        t.step("10 03")
        t.ecu.uds.extended_session()
        t.expect_eq(t.ecu.uds.read_session(), 3, "active session")

A failed check is recorded and the test goes on; t.require(...) stops the test at once. An exception that is
not a failed check (timeout, negative response that was not expected ...) ends the test with status ERROR.
"""
import importlib
import pkgutil
import threading
import time
import traceback

from core.uds_client import UdsNegative

PASS, FAIL, ERROR, SKIP, ABORT = "PASS", "FAIL", "ERROR", "SKIP", "ABORTED"

REGISTRY = []


class StopTest(Exception):
    """Raised by require() after a failed check."""


def testcase(tid, title, tags=(), req="", needs_hw=True):
    def deco(fn):
        REGISTRY.append(TestCase(tid, title, fn, tuple(tags), req))
        return fn
    return deco


class TestCase:
    __test__ = False

    def __init__(self, tid, title, fn, tags=(), req=""):
        self.id, self.title, self.fn, self.tags, self.req = tid, title, fn, tags, req


class TestResult:
    __test__ = False

    def __init__(self, case):
        self.case, self.status = case, PASS
        self.entries = []            # (time offset, kind, text) with kind step / pass / fail / info / error
        self.duration = 0.0
        self.error = ""

    def count(self, kind):
        return sum(1 for e in self.entries if e[1] == kind)


class Context:
    def __init__(self, ecu, result, limits=None, on_entry=None):
        self.ecu, self.result, self.limits = ecu, result, dict(limits or {})
        self._on_entry = on_entry
        self._t0 = time.monotonic()

    def _add(self, kind, text):
        self.result.entries.append((round(time.monotonic() - self._t0, 2), kind, text))
        if self._on_entry:
            self._on_entry()

    def step(self, text):
        self._add("step", text)

    def info(self, text):
        self._add("info", text)

    def check(self, condition, text, detail=""):
        self._add("pass" if condition else "fail", f"{text}" + (f"  ({detail})" if detail else ""))
        if not condition:
            self.result.status = FAIL
        return bool(condition)

    def require(self, condition, text, detail=""):
        if not self.check(condition, text, detail):
            raise StopTest()

    def expect_eq(self, actual, expected, what, detail=""):
        return self.check(actual == expected, what, f"expected {expected!r}, got {actual!r}" + (f" - {detail}" if detail else ""))

    def expect_near(self, actual, expected, tol, what):
        return self.check(abs(actual - expected) <= tol, what, f"expected {expected:.3g} +/- {tol:g}, got {actual:.3g}")

    def expect_range(self, actual, lo, hi, what):
        return self.check(lo <= actual <= hi, what, f"expected {lo:g} .. {hi:g}, got {actual:.3g}")

    def expect_nrc(self, fn, nrc, what):
        """fn must be answered with the negative response code nrc."""
        try:
            fn()
        except UdsNegative as e:
            return self.check(e.nrc == nrc, what, f"expected NRC 0x{nrc:02X}, got 0x{e.nrc:02X}")
        return self.check(False, what, f"expected NRC 0x{nrc:02X}, but the ECU answered positively")

    def wait(self, name, predicate, timeout, what):
        """Waits for a signal condition; records pass / fail and returns the value (None on timeout)."""
        from core.test_env import WaitTimeout
        try:
            v = self.ecu.wait_for(name, predicate, timeout)
            self.check(True, what, f"{name} = {v:g}")
            return v
        except WaitTimeout as e:
            self.check(False, what, str(e))
            return None

    def limit(self, key, default=None):
        return self.limits.get(key, default)


def load_tests(package="tests"):
    """Imports every module of the package so that their @testcase decorators register the tests."""
    pkg = importlib.import_module(package)
    for m in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{package}.{m.name}")
    return list(REGISTRY)


def select(cases, patterns=(), tags=()):
    out = []
    for c in cases:
        if patterns and not any(p.lower() in c.id.lower() or p.lower() in c.title.lower() for p in patterns):
            continue
        if tags and not set(tags) & set(c.tags):
            continue
        out.append(c)
    return out


class Runner:
    def __init__(self, ecu, limits=None, on_event=None):
        self.ecu, self.limits = ecu, limits or {}
        self.on_event = on_event or (lambda *_: None)      # (kind, case, result) kind: start / done
        self.abort = threading.Event()

    def run(self, cases):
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