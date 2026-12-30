#!/usr/bin/env python3
"""Correction-to-Rule Compiler.

Turns a one-off correction ("stop saying X", "always write dates as
YYYY-MM-DD") into a standing rule record plus a regression check that
fails if the same mistake comes back.

Standard library only. No network. Reads and writes only the files you
point it at.

Exit codes:
  0  success / candidate passes / no duplicates or conflicts found
  1  rule violations, duplicates, conflicts, or broken regressions found
  2  bad input (missing file, invalid JSON, invalid regex, empty text)
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "with",
    "please", "always", "never", "dont", "don't", "do", "not", "stop",
    "avoid", "use", "using", "write", "say", "saying", "when", "you",
    "your", "it", "is", "be", "this", "that", "instead", "rather",
}


class BadInput(Exception):
    pass


# ---------------------------------------------------------------- helpers

def slugify(text, limit=40):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:limit].strip("-") or "rule"


def make_id(rule_text, trigger):
    digest = hashlib.sha256((rule_text + "|" + trigger).encode()).hexdigest()[:6]
    return "rule-" + slugify(rule_text, 32) + "-" + digest


def keywords(text):
    words = re.findall(r"[a-z0-9']+", text.lower())
    seen, out = set(), []
    for w in words:
        if w not in STOPWORDS and len(w) > 2 and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def validate_date(value):
    try:
        datetime.date.fromisoformat(value)
    except (ValueError, TypeError):
        raise BadInput("date must be YYYY-MM-DD, got: %r" % (value,))
    return value


def compile_patterns(patterns, field):
    compiled = []
    for p in patterns:
        if not isinstance(p, str) or not p.strip():
            raise BadInput("%s entries must be non-empty strings" % field)
        try:
            compiled.append(re.compile(p, re.IGNORECASE))
        except re.error as exc:
            raise BadInput("invalid regex in %s: %r (%s)" % (field, p, exc))
    return compiled


def extract_forbidden(correction):
    """Heuristic: pull a forbidden phrase out of a plain correction.

    Handles quoted phrases first ('stop saying "per my last email"'),
    then simple negation shapes ('never use exclamation marks ...').
    Returns a list of regex patterns (possibly empty).
    """
    quoted = re.findall(r'"([^"]{2,80})"|\'([^\']{2,80})\'', correction)
    phrases = [a or b for a, b in quoted]
    if phrases:
        return [re.escape(p) for p in phrases]
    m = re.search(
        r"\b(?:never|don't|do not|stop|avoid|no more)\s+"
        r"(?:use|using|say|saying|write|writing|add|adding|include|including)?\s*"
        r"(.+?)(?:\s+in\s+|\s+when\s+|\s+for\s+|[.!]|$)",
        correction, re.IGNORECASE)
    if m:
        phrase = m.group(1).strip(" .!\"'")
        # Only trust short, concrete phrases; long tails are prose, not a pattern.
        if 2 <= len(phrase) <= 60 and len(phrase.split()) <= 6:
            return [re.escape(phrase)]
    return []


def normalize_rule(raw, defaults=None):
    """Validate and complete one rule record. Raises BadInput."""
    defaults = defaults or {}
    if not isinstance(raw, dict):
        raise BadInput("rule record must be a JSON object")
    correction = (raw.get("source_correction") or raw.get("correction")
                  or defaults.get("source_correction") or "")
    rule_text = (raw.get("rule") or defaults.get("rule") or correction).strip()
    if not rule_text:
        raise BadInput("a rule needs rule text or a source correction")
    if not correction:
        correction = rule_text
    trigger = (raw.get("trigger") or defaults.get("trigger") or "").strip()
    if not trigger:
        trigger = " ".join(keywords(correction)[:5]) or slugify(rule_text)
    scope = (raw.get("scope") or defaults.get("scope") or "global").strip() or "global"
    exceptions = raw.get("exceptions", defaults.get("exceptions", []))
    if isinstance(exceptions, str):
        exceptions = [exceptions]
    if not isinstance(exceptions, list) or not all(
            isinstance(e, str) and e.strip() for e in exceptions):
        raise BadInput("exceptions must be a list of non-empty strings")
    checks_in = raw.get("checks") or {}
    if not isinstance(checks_in, dict):
        raise BadInput("checks must be an object with forbid/require lists")
    forbid = raw.get("forbid", checks_in.get("forbid", defaults.get("forbid")))
    require = raw.get("require", checks_in.get("require", defaults.get("require")))
    if forbid is None:
        forbid = extract_forbidden(correction)
    if require is None:
        require = []
    for name, val in (("forbid", forbid), ("require", require)):
        if isinstance(val, str):
            val = [val]
        if not isinstance(val, list):
            raise BadInput("%s must be a list of regex patterns" % name)
        compile_patterns(val, name)  # validate now, fail loudly
        if name == "forbid":
            forbid = val
        else:
            require = val
    date = validate_date(raw.get("date") or defaults.get("date")
                         or datetime.date.today().isoformat())
    before = raw.get("before", defaults.get("before", ""))
    after = raw.get("after", defaults.get("after", ""))
    record = {
        "id": (raw.get("id") or defaults.get("id")
               or make_id(rule_text, trigger)),
        "trigger": trigger,
        "rule": rule_text,
        "scope": scope,
        "exceptions": exceptions,
        "source_correction": correction,
        "date": date,
        "checks": {"forbid": forbid, "require": require},
        "before": before,
        "after": after,
    }
    record["regression"] = build_regression(record)
    return record


def build_regression(record):
    """The check that must fail on the old mistake and pass on the fix."""
    checks = record["checks"]
    if checks["forbid"]:
        kind, pattern = "forbid", checks["forbid"][0]
    elif checks["require"]:
        kind, pattern = "require", checks["require"][0]
    else:
        kind, pattern = "manual", ""
    return {
        "name": "regression:" + record["id"],
        "kind": kind,
        "pattern": pattern,
        "should_fail_example": record.get("before", ""),
        "should_pass_example": record.get("after", ""),
        "note": ("Pattern check is heuristic: it catches the recorded "
                 "mistake shape, not every paraphrase."
                 if kind != "manual" else
                 "No pattern could be derived; review this rule by hand "
                 "or add forbid/require patterns."),
    }


def load_rules(path):
    p = Path(path)
    if not p.is_file():
        raise BadInput("rules file not found: %s" % path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BadInput("rules file is not valid JSON: %s" % exc)
    if isinstance(data, dict) and isinstance(data.get("rules"), list):
        data = data["rules"]
    if not isinstance(data, list):
        raise BadInput("rules file must contain a JSON list of rule records")
    return [normalize_rule(r) for r in data]


def save_rules(path, rules):
    Path(path).write_text(
        json.dumps(rules, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


def read_candidate(args):
    if getattr(args, "text", None):
        text = args.text
    elif getattr(args, "candidate", None):
        p = Path(args.candidate)
        if not p.is_file():
            raise BadInput("candidate file not found: %s" % args.candidate)
        text = p.read_text(encoding="utf-8")
    else:
        raise BadInput("provide --text or --candidate FILE")
    if not text.strip():
        raise BadInput("candidate text is empty")
    return text


# ---------------------------------------------------------------- checking

def check_candidate(rules, candidate, scope=None):
    """Return (violations, applied_ids, skipped) for one candidate text."""
    violations, applied, skipped = [], [], []
    for rule in rules:
        if scope and rule["scope"] not in ("global", scope):
            skipped.append({"id": rule["id"], "reason": "scope mismatch"})
            continue
        hit_exception = next(
            (e for e in rule["exceptions"]
             if e.lower() in candidate.lower()), None)
        if hit_exception:
            skipped.append({"id": rule["id"],
                            "reason": "exception present: " + hit_exception})
            continue
        trigger_words = keywords(rule["trigger"])
        trigger_hit = any(
            re.search(r"\b" + re.escape(w) + r"\b", candidate, re.IGNORECASE)
            for w in trigger_words)
        rule_violations = []
        for pattern in rule["checks"]["forbid"]:
            m = re.search(pattern, candidate, re.IGNORECASE)
            if m:
                rule_violations.append({
                    "id": rule["id"], "kind": "forbidden-pattern",
                    "pattern": pattern, "matched": m.group(0),
                    "rule": rule["rule"]})
        if trigger_hit:
            for pattern in rule["checks"]["require"]:
                if not re.search(pattern, candidate, re.IGNORECASE):
                    rule_violations.append({
                        "id": rule["id"], "kind": "missing-required-pattern",
                        "pattern": pattern, "matched": "",
                        "rule": rule["rule"]})
        if trigger_hit or rule_violations:
            applied.append(rule["id"])
        violations.extend(rule_violations)
    return violations, applied, skipped


def find_duplicates(rules):
    seen, dupes = {}, []
    for rule in rules:
        key = (" ".join(keywords(rule["rule"])),
               " ".join(sorted(keywords(rule["trigger"]))),
               rule["scope"].lower())
        if key in seen:
            dupes.append({"id": rule["id"], "duplicate_of": seen[key]})
        else:
            seen[key] = rule["id"]
    return dupes


def find_conflicts(rules):
    conflicts = []
    for i, a in enumerate(rules):
        for b in rules[i + 1:]:
            shared_trigger = set(keywords(a["trigger"])) & set(keywords(b["trigger"]))
            if not shared_trigger:
                continue
            for pattern in a["checks"]["forbid"]:
                if pattern in b["checks"]["require"]:
                    conflicts.append({
                        "ids": [a["id"], b["id"]], "pattern": pattern,
                        "reason": "one rule forbids what the other requires"})
            for pattern in b["checks"]["forbid"]:
                if pattern in a["checks"]["require"]:
                    conflicts.append({
                        "ids": [b["id"], a["id"]], "pattern": pattern,
                        "reason": "one rule forbids what the other requires"})
            a_neg = bool(re.search(r"\b(never|don't|do not|avoid)\b",
                                   a["rule"], re.IGNORECASE))
            b_neg = bool(re.search(r"\b(never|don't|do not|avoid)\b",
                                   b["rule"], re.IGNORECASE))
            shared_rule_words = (set(keywords(a["rule"]))
                                 & set(keywords(b["rule"])))
            if a_neg != b_neg and len(shared_rule_words) >= 2:
                conflicts.append({
                    "ids": [a["id"], b["id"]],
                    "pattern": " ".join(sorted(shared_rule_words)),
                    "reason": "opposing always/never wording on shared terms"})
    return conflicts


# ---------------------------------------------------------------- commands

def emit(payload, as_json, human_lines):
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for line in human_lines:
            print(line)


def cmd_compile(args):
    defaults = {
        "trigger": args.trigger, "rule": args.rule, "scope": args.scope,
        "exceptions": args.exception or None,
        "forbid": args.forbid, "require": args.require,
        "id": args.id, "date": args.date,
        "before": args.before or "", "after": args.after or "",
    }
    defaults = {k: v for k, v in defaults.items() if v not in (None, "")}
    if args.input:
        p = Path(args.input)
        if not p.is_file():
            raise BadInput("correction file not found: %s" % args.input)
        raw_text = p.read_text(encoding="utf-8")
        if p.suffix == ".json":
            try:
                raw = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                raise BadInput("correction JSON is invalid: %s" % exc)
        else:
            raw = {"source_correction": raw_text.strip()}
    elif args.text:
        raw = {"source_correction": args.text}
    else:
        raise BadInput("provide --text or --input FILE")
    if isinstance(raw, dict) and not (
            raw.get("source_correction") or raw.get("correction")
            or raw.get("rule")):
        raise BadInput("correction needs a correction, source_correction, "
                       "or rule field")
    record = normalize_rule(raw, defaults)
    if args.out:
        existing = load_rules(args.out) if Path(args.out).is_file() else []
        same = [r for r in existing if r["id"] == record["id"]]
        if same and not args.replace:
            raise BadInput("rule id already exists in %s: %s "
                           "(use --replace to overwrite)"
                           % (args.out, record["id"]))
        existing = [r for r in existing if r["id"] != record["id"]]
        existing.append(record)
        save_rules(args.out, existing)
    lines = [
        "Compiled rule " + record["id"],
        "  trigger:  " + record["trigger"],
        "  rule:     " + record["rule"],
        "  scope:    " + record["scope"],
        "  forbid:   " + (", ".join(record["checks"]["forbid"]) or "(none)"),
        "  require:  " + (", ".join(record["checks"]["require"]) or "(none)"),
        "  regression: %s %s" % (record["regression"]["kind"],
                                  record["regression"]["pattern"]),
    ]
    if args.out:
        lines.append("  written to " + args.out)
    emit(record, args.json, lines)
    return 0


def cmd_check(args):
    rules = load_rules(args.rules)
    candidate = read_candidate(args)
    violations, applied, skipped = check_candidate(rules, candidate, args.scope)
    payload = {"passed": not violations, "violations": violations,
               "applied_rules": applied, "skipped": skipped,
               "rules_total": len(rules)}
    if violations:
        lines = ["FAIL: %d violation(s)" % len(violations)]
        for v in violations:
            lines.append("  [%s] %s: pattern %r matched %r"
                         % (v["id"], v["kind"], v["pattern"], v["matched"]))
            lines.append("      rule: " + v["rule"])
    else:
        lines = ["PASS: no rule violations (%d rule(s) checked, %d applied)"
                 % (len(rules), len(applied))]
    emit(payload, args.json, lines)
    return 1 if violations else 0


def cmd_list(args):
    rules = load_rules(args.rules)
    lines = ["%d rule(s)" % len(rules)]
    for r in rules:
        lines.append("  %s [%s] trigger=%r rule=%r"
                     % (r["id"], r["scope"], r["trigger"], r["rule"]))
    emit({"count": len(rules), "rules": rules}, args.json, lines)
    return 0


def cmd_dedupe(args):
    rules = load_rules(args.rules)
    dupes = find_duplicates(rules)
    if dupes and args.write:
        drop = {d["id"] for d in dupes}
        kept = [r for r in rules if r["id"] not in drop]
        save_rules(args.rules, kept)
        payload = {"duplicates": dupes, "removed": len(dupes),
                   "remaining": len(kept)}
        emit(payload, args.json,
             ["Removed %d duplicate(s); %d rule(s) remain"
              % (len(dupes), len(kept))])
        return 0
    lines = (["No duplicates found"] if not dupes else
             ["%d duplicate(s) found (rerun with --write to remove)"
              % len(dupes)]
             + ["  %s duplicates %s" % (d["id"], d["duplicate_of"])
                for d in dupes])
    emit({"duplicates": dupes}, args.json, lines)
    return 1 if dupes else 0


def cmd_conflicts(args):
    rules = load_rules(args.rules)
    conflicts = find_conflicts(rules)
    lines = (["No conflicts found"] if not conflicts else
             ["%d conflict(s) found" % len(conflicts)]
             + ["  %s vs %s: %s (%s)" % (c["ids"][0], c["ids"][1],
                                          c["reason"], c["pattern"])
                for c in conflicts])
    emit({"conflicts": conflicts}, args.json, lines)
    return 1 if conflicts else 0


def cmd_regress(args):
    rules = load_rules(args.rules)
    results, broken = [], 0
    for rule in rules:
        reg = rule["regression"]
        entry = {"id": rule["id"], "kind": reg["kind"], "checks": []}
        if reg["kind"] == "manual":
            entry["status"] = "manual-review"
        else:
            status = "ok"
            if reg["should_fail_example"]:
                v, _, _ = check_candidate([rule], reg["should_fail_example"])
                ok = bool(v)
                entry["checks"].append(
                    {"example": "before", "expected": "fail",
                     "got": "fail" if v else "pass", "ok": ok})
                status = "ok" if ok else "broken"
            if reg["should_pass_example"]:
                v, _, _ = check_candidate([rule], reg["should_pass_example"])
                ok = not v
                entry["checks"].append(
                    {"example": "after", "expected": "pass",
                     "got": "fail" if v else "pass", "ok": ok})
                if not ok:
                    status = "broken"
            if not entry["checks"]:
                status = "no-examples"
            entry["status"] = status
            if status == "broken":
                broken += 1
        results.append(entry)
    lines = ["Regression results:"]
    for e in results:
        lines.append("  %s: %s (%s)" % (e["id"], e["status"], e["kind"]))
    if broken:
        lines.append("%d broken regression(s): the recorded mistake no "
                     "longer fails, or the fix no longer passes" % broken)
    emit({"results": results, "broken": broken}, args.json, lines)
    return 1 if broken else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compile corrections into standing rules with "
                    "regression checks, then check candidates against them.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("compile", help="compile a correction into a rule")
    p.add_argument("--text", help="correction text")
    p.add_argument("--input", help="correction .json or .txt file")
    p.add_argument("--trigger")
    p.add_argument("--rule")
    p.add_argument("--scope")
    p.add_argument("--exception", action="append")
    p.add_argument("--forbid", action="append",
                   help="regex that must not appear (repeatable)")
    p.add_argument("--require", action="append",
                   help="regex that must appear when trigger hits (repeatable)")
    p.add_argument("--before", help="example of the old mistake")
    p.add_argument("--after", help="example of the corrected version")
    p.add_argument("--id")
    p.add_argument("--date", help="YYYY-MM-DD (default: today)")
    p.add_argument("--out", help="append the rule to this rules JSON file")
    p.add_argument("--replace", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compile)

    p = sub.add_parser("check", help="check a candidate against rules")
    p.add_argument("--rules", required=True)
    p.add_argument("--text")
    p.add_argument("--candidate", help="candidate text file")
    p.add_argument("--scope")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_check)

    for name, func, helptext in (
            ("list", cmd_list, "list rules"),
            ("conflicts", cmd_conflicts, "detect conflicting rules"),
            ("regress", cmd_regress, "run embedded regression examples")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--rules", required=True)
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=func)

    p = sub.add_parser("dedupe", help="find (and optionally remove) duplicates")
    p.add_argument("--rules", required=True)
    p.add_argument("--write", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_dedupe)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BadInput as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}))
        else:
            print("error: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
