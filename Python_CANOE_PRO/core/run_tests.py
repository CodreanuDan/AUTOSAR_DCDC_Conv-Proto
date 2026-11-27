"""
Headless test runner:   python run_tests.py --port COM4 [--config config/CanoeMasterConfig_DCC_v3.yaml]
                                            [-k routine] [--tag dtc] [--list] [--limit vin_ov=16] [--report-dir .]
Needs pyserial. Exit code 0 = everything passed, 1 = failures / errors, 2 = setup problem.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.config_loader import ConfigLoader
from core.test_env import Ecu
from core.test_framework import Runner, load_tests, select, PASS
from core.test_report import save, summary
from core.uds_client import SerialUdsLink


def main(argv=None):
    ap = argparse.ArgumentParser(description="DC-DC ECU automated tests")
    ap.add_argument("--config", default=os.path.join("config", "CanoeMasterConfig_DCC_v3.yaml"))
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int)
    ap.add_argument("-k", action="append", default=[], help="run tests whose id or title contains this text (repeatable)")
    ap.add_argument("--tag", action="append", default=[], help="run tests with this tag (repeatable)")
    ap.add_argument("--skip-slow", action="store_true", help="skip tests tagged 'slow'")
    ap.add_argument("--list", action="store_true", help="list the selected tests and exit")
    ap.add_argument("--limit", action="append", default=[], help="override a limit, e.g. vin_ov=16 (repeatable)")
    ap.add_argument("--report-dir", default=".")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the UDS traffic")
    a = ap.parse_args(argv)

    cases = select(load_tests("tests"), a.k, a.tag)
    if a.skip_slow:
        cases = [c for c in cases if "slow" not in c.tags]
    if a.list:
        for c in cases:
            print(f"{c.id:24s} {c.title}   [{', '.join(c.tags)}]")
        print(f"{len(cases)} tests")
        return 0
    if not cases:
        print("no test selected")
        return 2

    cfg = ConfigLoader.load_config(a.config)
    port = a.port or f"COM{cfg['com_port']}"
    baud = a.baud or cfg["baudrate"]
    limits = {}
    for item in a.limit:
        k, v = item.split("=")
        limits[k] = float(v)

    log = print if a.verbose else None
    headers = {int(f["header_hex"], 16) for f in cfg["frames"]}
    try:
        link = SerialUdsLink(port, baud, headers, cfg["nrc_dict"], log)
    except Exception as e:
        print(f"cannot open {port}: {e}")
        return 2
    ecu = Ecu(link.client, cfg, log)

    def on_event(kind, case, res):
        if kind == "start":
            print(f"{case.id:24s} {case.title} ...", end="", flush=True)
        else:
            print(f"  {res.status}  ({res.duration:.1f} s)")
            for t, k, text in res.entries:
                if k in ("fail", "error"):
                    print(f"      {k.upper()}: {text}")

    started = time.time()
    runner = Runner(ecu, limits, on_event)
    try:
        results = runner.run(cases)
    except KeyboardInterrupt:
        runner.abort.set()
        results = []
    finally:
        ecu.cleanup()
        link.close()
    if not results:
        return 2
    path = save(results, a.report_dir, cfg["project_name"], started, {"Port": f"{port} @ {baud}", "Config": a.config})
    s = summary(results)
    print(f"\n{len(results)} tests: {s['PASS']} passed, {s['FAIL']} failed, {s['ERROR']} errors, {s['SKIP']} without checks")
    print(f"report: {path}")
    return 0 if s["FAIL"] == 0 and s["ERROR"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())