"""HTML + JSON report of a test run (same look as the coding / BZD reports). Works without the GUI."""
import html
import json
import os
import time

from core.test_framework import PASS, FAIL, ERROR, SKIP, ABORT

REPORT_DIR = os.path.join("test_automation", "reports")


def summary(results):
    s = {k: 0 for k in (PASS, FAIL, ERROR, SKIP, ABORT)}
    for r in results:
        s[r.status] += 1
    return s


def build_html(results, project="", started=None, env=None):
    esc = html.escape
    s = summary(results)
    verdict = "PASSED" if s[FAIL] == 0 and s[ERROR] == 0 and s[ABORT] == 0 else "FAILED"
    vcls = "ok" if verdict == "PASSED" else "bad"
    cls = {PASS: "ok", FAIL: "bad", ERROR: "bad", SKIP: "grey", ABORT: "warn"}
    total_t = sum(r.duration for r in results)

    rows = "".join(
        f"<tr><td><a href='#{esc(r.case.id)}'>{esc(r.case.id)}</a></td><td>{esc(r.case.title)}</td><td>{esc(', '.join(r.case.tags))}</td>"
        f"<td>{esc(r.case.req)}</td><td>{r.count('pass')}/{r.count('pass') + r.count('fail')}</td><td>{r.duration:.1f} s</td>"
        f"<td class='{cls[r.status]}'>{r.status}</td></tr>" for r in results)

    detail = ""
    kind_cls = {"pass": "ok", "fail": "bad", "error": "bad", "step": "step", "info": "grey", "trace": "raw"}
    mark = {"pass": "PASS", "fail": "FAIL", "error": "ERROR", "step": "&rarr;", "info": "i", "trace": ""}
    for r in results:
        lines = ""
        for t, kind, text in r.entries:
            if kind == "trace":
                lines += f"<pre class='raw'>{esc(text)}</pre>"
            else:
                lines += f"<div class='{kind_cls.get(kind, '')}'><span class='t'>{t:6.2f}</span> <b>{mark[kind]}</b> {esc(text)}</div>"
        detail += (f"<h3 id='{esc(r.case.id)}'>{esc(r.case.id)} &ndash; {esc(r.case.title)} "
                   f"<span class='{cls[r.status]}'>[{r.status}]</span></h3><div class='log'>{lines}</div>")

    meta = "".join(f"<tr><td>{esc(k)}</td><td>{esc(str(v))}</td></tr>" for k, v in
                   [("Project", project), ("Started", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(started or time.time())))]
                   + list((env or {}).items()))
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>ECU test report {verdict}</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;margin:30px;color:#222}}h1{{margin-bottom:0}}h2{{margin-top:26px}}h3{{margin-top:22px;font-size:15px}}
table{{border-collapse:collapse;margin-top:8px;width:100%}}th,td{{border:1px solid #bbb;padding:5px 9px;text-align:left;font-size:13px}}
th{{background:#e8e8e8}}.meta td{{border:none;padding:2px 14px 2px 0}}.ok{{color:#0a7d32}}.bad{{color:#c62828}}.warn{{color:#b26a00}}.grey{{color:#999}}
.step{{color:#1565c0}}.log{{font-family:Consolas,monospace;font-size:12px;background:#fafafa;border:1px solid #e0e0e0;padding:8px 10px}}
.log div{{padding:1px 0}}.t{{color:#999}}.raw{{color:#777;font-size:11px;white-space:pre-wrap}}
.badge{{display:inline-block;padding:4px 14px;border-radius:4px;color:#fff;font-weight:bold;font-size:18px}}
.badge.ok{{background:#0a7d32}}.badge.bad{{background:#c62828}}td.ok,td.bad,td.warn,td.grey{{font-weight:bold}}</style></head><body>
<h1>ECU test report</h1><span class="badge {vcls}">{verdict}</span>
<table class="meta">{meta}</table>
<h2>Summary</h2><p>{len(results)} tests: <span class="ok">{s[PASS]} passed</span>, <span class="bad">{s[FAIL]} failed</span>,
<span class="bad">{s[ERROR]} errors</span>, <span class="grey">{s[SKIP]} without checks</span>, <span class="warn">{s[ABORT]} aborted</span> &ndash; {total_t:.0f} s</p>
<table><tr><th>ID</th><th>Title</th><th>Tags</th><th>Requirement</th><th>Checks</th><th>Time</th><th>Result</th></tr>{rows}</table>
<h2>Details</h2>{detail}</body></html>"""


def to_json(results, project="", started=None):
    return json.dumps({
        "project": project, "started": started, "summary": summary(results),
        "tests": [{"id": r.case.id, "title": r.case.title, "tags": list(r.case.tags), "req": r.case.req, "status": r.status,
                   "duration": round(r.duration, 2), "entries": [list(e) for e in r.entries]} for r in results]}, indent=1)


def save(results, base_dir, project="", started=None, env=None):
    """Writes <base_dir>/test_automation/reports/TestReport_<time>.html/.json. Returns the html path."""
    d = os.path.join(base_dir, REPORT_DIR)
    os.makedirs(d, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(started or time.time()))
    p = os.path.join(d, f"TestReport_{stamp}.html")
    with open(p, "w", encoding="utf-8") as f:
        f.write(build_html(results, project, started, env))
    with open(p[:-5] + ".json", "w", encoding="utf-8") as f:
        f.write(to_json(results, project, started))
    return p