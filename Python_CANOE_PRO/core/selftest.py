import sys, time
sys.path.insert(0, ".")
from core.config_loader import ConfigLoader
from core.uds_client import UdsClient
from core.test_env import Ecu
from core.test_framework import Runner, load_tests, select
from core.test_report import save, summary
from fake_ecu import FakeEcu

cfg = ConfigLoader.load_config("/home/claude/repo/Python_CANOE_PRO/config/CanoeMasterConfig_DCC_v3.yaml")
headers = {int(f["header_hex"], 16) for f in cfg["frames"]}
fake = FakeEcu(None)
uds = UdsClient(fake.send, headers, cfg["nrc_dict"])
fake.client = uds
ecu = Ecu(uds, cfg)
pats = sys.argv[1:]
cases = select(load_tests("tests"), pats)
def ev(kind, case, res):
    if kind == "done":
        print(f"{case.id:26s} {res.status:6s} {res.duration:5.1f}s", *[f"| {t}" for _, k, t in res.entries if k in ("fail", "error")])
t0 = time.time()
res = Runner(ecu, {}, ev).run(cases)
print(summary(res), f"{time.time()-t0:.0f}s")
print(save(res, "/tmp/claude-0/-home-claude/83f69ee5-d224-573e-b2ef-508b9f2dd279/scratchpad/ta/out", "selftest", t0))