"""Writes a short table of the test results to the GitHub Actions run page."""
import json, os, sys
import xml.etree.ElementTree as ET

title, junit = sys.argv[1], sys.argv[2]
extra = sys.argv[3:]
root = ET.parse(junit).getroot()
suite = root if root.tag == "testsuite" else root.find("testsuite")
total, fail = int(suite.get("tests")), int(suite.get("failures")) + int(suite.get("errors"))
skip = int(suite.get("skipped", 0))
lines = [f"## {title}", "", "| Total | Passed | Failed | Skipped | Time (s) |", "|---|---|---|---|---|",
         f"| {total} | {total - fail - skip} | {fail} | {skip} | {float(suite.get('time')):.2f} |", ""]
lines += ["| Test | Result |", "|---|---|"]
for case in suite.iter("testcase"):
    ok = case.find("failure") is None and case.find("error") is None
    lines.append(f"| {case.get('name')} | {'Passed' if ok else 'FAILED'} |")
for item in extra:
    if item.endswith("coverage.xml"):
        cov = ET.parse(item).getroot()
        lines += ["", f"**Coverage:** lines {float(cov.get('line-rate')) * 100:.1f}%, "
                      f"branches {float(cov.get('branch-rate')) * 100:.1f}%"]
    if item.endswith("bandit.json"):
        res = json.load(open(item))["results"]
        count = {s: sum(r["issue_severity"] == s for r in res) for s in ("HIGH", "MEDIUM", "LOW")}
        lines += ["", f"**Bandit security scan:** {len(res)} findings "
                      f"(High {count['HIGH']}, Medium {count['MEDIUM']}, Low {count['LOW']})"]
with open(os.environ.get("GITHUB_STEP_SUMMARY", "/dev/stdout"), "a") as f:
    f.write("\n".join(lines) + "\n")
