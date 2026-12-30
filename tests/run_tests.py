#!/usr/bin/env python3
"""Tests for rule_compiler.py. Run: python3 tests/run_tests.py"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "rule_compiler.py"
passed = failed = 0
failures = []


def run(*args):
    proc = subprocess.run([sys.executable, str(SCRIPT), *args],
                          capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def check(name, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print("ok   " + name)
    else:
        failed += 1
        failures.append(name)
        print("FAIL " + name + (" :: " + detail if detail else ""))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rules = str(tmp / "rules.json")

        # 1-4: compile from quoted correction text
        code, out, _ = run("compile", "--text",
                           'Stop saying "per my last email" in client messages.',
                           "--trigger", "client email", "--scope", "client-email",
                           "--date", "2026-01-15",
                           "--before", "Hi, per my last email, pay up.",
                           "--after", "Hi, a quick note on the invoice.",
                           "--out", rules, "--json")
        rec = json.loads(out) if code == 0 else {}
        check("compile quoted correction exits 0", code == 0, out)
        check("rule record has all mandatory fields",
              all(k in rec for k in ("id", "trigger", "rule", "scope",
                                     "exceptions", "source_correction",
                                     "date", "checks", "regression")))
        check("quoted phrase becomes a forbid pattern",
              bool(rec.get("checks", {}).get("forbid"))
              and "per" in rec["checks"]["forbid"][0])
        check("regression carries before/after examples",
              rec.get("regression", {}).get("should_fail_example", "")
              .startswith("Hi, per")
              and rec["regression"]["should_pass_example"].startswith("Hi, a"))

        # 5-6: compile from JSON file with explicit patterns
        corr = tmp / "corr.json"
        corr.write_text(json.dumps({
            "source_correction": "Dates keep coming out as 12/30/2026.",
            "trigger": "report date", "scope": "reports",
            "rule": "Write report dates as YYYY-MM-DD.",
            "forbid": [r"\b\d{1,2}/\d{1,2}/\d{4}\b"],
            "require": [r"\b\d{4}-\d{2}-\d{2}\b"],
            "date": "2026-01-16",
            "before": "Report date: 12/30/2026.",
            "after": "Report date: 2026-12-30."}))
        code, out, _ = run("compile", "--input", str(corr),
                           "--out", rules, "--json")
        check("compile JSON correction exits 0", code == 0, out)
        check("explicit forbid/require patterns kept",
              json.loads(out)["checks"]["require"] == [r"\b\d{4}-\d{2}-\d{2}\b"])

        # 7-9: check catches violations, passes clean text
        code, out, _ = run("check", "--rules", rules, "--text",
                           "Per my last email, report date 12/30/2026.")
        check("violating candidate exits 1", code == 1)
        check("violation report names the matched text",
              "per my last email" in out.lower() and "12/30/2026" in out)
        code, out, _ = run("check", "--rules", rules, "--text",
                           "A quick note: report date 2026-12-30.")
        check("clean candidate exits 0", code == 0 and "PASS" in out, out)

        # 10: check --json shape
        code, out, _ = run("check", "--rules", rules, "--text",
                           "per my last email", "--json")
        payload = json.loads(out)
        check("check --json reports passed=false with violations",
              code == 1 and payload["passed"] is False
              and len(payload["violations"]) >= 1)

        # 11: missing required pattern only when trigger present
        code, _, _ = run("check", "--rules", rules, "--text",
                         "The report is ready when you are.")
        check("require fires when trigger word present, pattern missing",
              code == 1)
        code, _, _ = run("check", "--rules", rules, "--text",
                         "Lunch at noon tomorrow?")
        check("require stays quiet when trigger absent", code == 0)

        # 13: exception phrase skips the rule
        code, out, _ = run("compile", "--text",
                           'Never add "URGENT" to a subject line.',
                           "--trigger", "subject line", "--scope", "email",
                           "--exception", "server down",
                           "--out", rules, "--json")
        check("compile with exception exits 0", code == 0, out)
        code, out, _ = run("check", "--rules", rules, "--text",
                           "URGENT: server down, subject line follows")
        check("exception phrase skips its rule", code == 0, out)
        code, _, _ = run("check", "--rules", rules, "--text",
                         "URGENT: quarterly subject line")
        check("same phrase without exception still fails", code == 1)

        # 16: scope filter
        code, _, _ = run("check", "--rules", rules, "--scope", "reports",
                         "--text", "per my last email")
        check("scope filter skips other-scope rules", code == 0)

        # 17-18: list
        code, out, _ = run("list", "--rules", rules, "--json")
        check("list --json counts compiled rules",
              code == 0 and json.loads(out)["count"] == 3, out)
        code, out, _ = run("list", "--rules", rules)
        check("list human output shows count", "3 rule(s)" in out)

        # 19-21: dedupe
        dupe_rules = tmp / "dupes.json"
        base = json.loads(Path(rules).read_text())
        dupe_rules.write_text(json.dumps(base + [dict(base[0], id="rule-copy")]))
        code, out, _ = run("dedupe", "--rules", str(dupe_rules))
        check("dedupe finds duplicate, exits 1", code == 1 and "duplicate" in out)
        code, out, _ = run("dedupe", "--rules", str(dupe_rules), "--write")
        check("dedupe --write removes duplicate", code == 0
              and len(json.loads(dupe_rules.read_text())) == 3)
        code, _, _ = run("dedupe", "--rules", str(dupe_rules))
        check("dedupe clean file exits 0", code == 0)

        # 22-23: conflicts
        conflict_rules = tmp / "conflicts.json"
        conflict_rules.write_text(json.dumps([
            {"id": "rule-a", "trigger": "subject line",
             "rule": "Never put URGENT in a subject line.",
             "source_correction": "x", "date": "2026-01-01",
             "checks": {"forbid": ["URGENT"], "require": []}},
            {"id": "rule-b", "trigger": "subject line",
             "rule": "Always put URGENT in a subject line.",
             "source_correction": "y", "date": "2026-01-02",
             "checks": {"forbid": [], "require": ["URGENT"]}}]))
        code, out, _ = run("conflicts", "--rules", str(conflict_rules))
        check("conflicts detects forbid-vs-require clash",
              code == 1 and "conflict" in out.lower(), out)
        code, _, _ = run("conflicts", "--rules", rules)
        check("conflicts clean file exits 0", code == 0)

        # 24-25: regress passes on shipped examples, fails when broken
        code, out, _ = run("regress", "--rules", rules)
        check("regress ok on compiled rules", code == 0 and "ok" in out, out)
        broken = tmp / "broken.json"
        broken.write_text(json.dumps([{
            "id": "rule-broken", "trigger": "email",
            "rule": "Never say hello in email.",
            "source_correction": "x", "date": "2026-01-01",
            "checks": {"forbid": ["hello"], "require": []},
            "before": "A perfectly clean note.",
            "after": "hello there"}]))
        code, out, _ = run("regress", "--rules", str(broken))
        check("regress exits 1 when before passes / after fails",
              code == 1 and "broken" in out, out)

        # 26: manual regression when no pattern derivable
        code, out, _ = run("compile", "--text",
                           "Be warmer in tone overall, please.",
                           "--json")
        check("patternless correction compiles as manual regression",
              code == 0 and json.loads(out)["regression"]["kind"] == "manual",
              out)

        # 27: negation extraction without quotes
        code, out, _ = run("compile", "--text",
                           "Never use exclamation marks in subject lines.",
                           "--json")
        check("negation phrase extracted as forbid pattern",
              code == 0 and "exclamation" in
              json.loads(out)["checks"]["forbid"][0], out)

        # 28-33: bad input handling, all exit 2
        code, _, err = run("compile", "--text", "")
        check("empty correction exits 2", code == 2)
        code, _, _ = run("compile", "--input", str(tmp / "missing.json"))
        check("missing correction file exits 2", code == 2)
        bad = tmp / "bad.json"
        bad.write_text("{not json")
        code, _, _ = run("compile", "--input", str(bad))
        check("invalid correction JSON exits 2", code == 2)
        code, _, _ = run("compile", "--text", "Never say x.",
                         "--forbid", "[unclosed")
        check("invalid regex exits 2", code == 2)
        code, _, _ = run("compile", "--text", "Never say x.",
                         "--date", "30-12-2026")
        check("invalid date exits 2", code == 2)
        code, _, _ = run("check", "--rules", str(tmp / "nope.json"),
                         "--text", "hello")
        check("missing rules file exits 2", code == 2)
        notlist = tmp / "notlist.json"
        notlist.write_text(json.dumps({"hello": "world"}))
        code, _, _ = run("list", "--rules", str(notlist))
        check("rules file that is not a list exits 2", code == 2)
        code, _, _ = run("check", "--rules", rules, "--text", "   ")
        check("empty candidate exits 2", code == 2)

        # 36: duplicate id refused, --replace overwrites
        code, _, err = run("compile", "--input", str(corr), "--out", rules)
        check("duplicate rule id refused with exit 2", code == 2, err)
        code, _, _ = run("compile", "--input", str(corr), "--out", rules,
                         "--replace")
        check("--replace overwrites same id", code == 0)

        # 38: shipped examples behave as documented
        ex_rules = str(ROOT / "examples" / "rules.json")
        code, _, _ = run("check", "--rules", ex_rules, "--candidate",
                         str(ROOT / "examples" / "candidate-bad.txt"))
        check("shipped bad candidate fails", code == 1)
        code, _, _ = run("check", "--rules", ex_rules, "--candidate",
                         str(ROOT / "examples" / "candidate-good.txt"))
        check("shipped good candidate passes", code == 0)
        code, _, _ = run("regress", "--rules", ex_rules)
        check("shipped examples pass regression", code == 0)

    print("\n%d passed, %d failed, %d total"
          % (passed, failed, passed + failed))
    if failures:
        print("failures: " + ", ".join(failures))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
