---
name: correction-to-rule-compiler
description: Compile a one-off correction from your user into a standing rule record (id, trigger, rule, scope, exceptions, source correction, date) with a regression check that fails if the same mistake returns. Use when a user corrects you, says "remember this", "never do that again", or "always do it this way", and when checking a draft or planned action against rules recorded earlier.
---

# Correction-to-Rule Compiler

A correction that lives only in chat history dies with the chat. This
skill compiles each correction into a small, inspectable rule record
plus a regression check, so the same mistake gets caught by a test
instead of by your user a second time.

The compiler is `scripts/rule_compiler.py` (Python 3.8+, standard
library only, no network). It reads and writes only files you point it
at. Example JSON files ship with a trailing `.txt` in some packages
(`examples/rules.json.txt`); drop the trailing `.txt` before use.

## When to use this

- The user corrects your output: "stop saying X", "dates go the other
  way", "never send that without asking".
- The user states a standing preference: "always…", "from now on…",
  "remember that…".
- Before sending or publishing a draft, to check it against every rule
  recorded so far.
- When rules pile up and you need to see duplicates or contradictions
  before they start fighting each other.

Do not use it to store secrets, credentials, or personal data. A rule
record is plain text meant to be read, diffed, and shared.

## The rule record

Every compiled rule has exactly these core fields, plus checks:

```json
{
  "id": "rule-in-client-messages-never-use-the-908fe9",
  "trigger": "client email follow-up",
  "rule": "In client messages, never use the phrase \"per my last email\"; restate the point neutrally instead.",
  "scope": "client-email",
  "exceptions": ["internal draft"],
  "source_correction": "Stop saying \"per my last email\" in client messages, it sounds annoyed.",
  "date": "2026-01-15",
  "checks": {"forbid": ["per\\ my\\ last\\ email"], "require": []},
  "before": "Hi team, per my last email, the invoice is still unpaid.",
  "after": "Hi team, a quick note that the invoice is still unpaid.",
  "regression": {
    "name": "regression:rule-in-client-messages-never-use-the-908fe9",
    "kind": "forbid",
    "pattern": "per\\ my\\ last\\ email",
    "should_fail_example": "Hi team, per my last email, the invoice is still unpaid.",
    "should_pass_example": "Hi team, a quick note that the invoice is still unpaid."
  }
}
```

Why each field earns its place:

- **id** — stable handle for citing, replacing, or retiring one rule.
- **trigger** — the situation the rule applies to; its keywords decide
  when `require` checks fire.
- **rule** — the standing instruction, written so it still makes sense
  months later without the original conversation.
- **scope** — where it applies (`client-email`, `reports`, `global`).
  A rule for reports should not police a chat message.
- **exceptions** — phrases that mark a legitimate exception; if one
  appears in the candidate, the rule is skipped and the skip is
  reported, never silent.
- **source_correction** — the user's own words, kept verbatim, so the
  rule can be audited against what was actually asked.
- **date** — when the correction was made; stale rules get reviewed,
  not obeyed forever by inertia.
- **before / after** — the mistake and the fix, as concrete text. These
  become the regression examples.

## Workflow

### 1. Capture the correction faithfully

Quote the user's correction as `source_correction`. Do not paraphrase
it into something stronger or weaker than what was said. If the scope
is ambiguous ("never do that" — everywhere, or just in reports?), ask
one short question or record the narrower scope and say so.

### 2. Compile it

From plain text (quoted phrases and simple "never use X" shapes are
turned into `forbid` patterns automatically):

```bash
python3 scripts/rule_compiler.py compile \
  --text 'Stop saying "per my last email" in client messages.' \
  --trigger "client email follow-up" --scope client-email \
  --before "Hi team, per my last email, the invoice is still unpaid." \
  --after "Hi team, a quick note that the invoice is still unpaid." \
  --out rules.json
```

From a JSON file when the check needs real patterns (see
`examples/correction-date-format.json`):

```bash
python3 scripts/rule_compiler.py compile \
  --input examples/correction-date-format.json --out rules.json
```

Always supply `--before` and `--after` when you can. A rule without
examples still compiles, but its regression has nothing to run and is
reported as `no-examples` or `manual-review` — weaker protection, and
the tool says so instead of pretending otherwise.

If a correction cannot be expressed as a pattern ("be warmer in
tone"), compile it anyway: the regression kind becomes `manual`, the
rule is on record, and a human or agent reviews it by eye. Never invent
a pattern that does not match the correction just to look automated.

### 3. Check candidates before they go out

```bash
python3 scripts/rule_compiler.py check --rules rules.json \
  --candidate draft.txt
python3 scripts/rule_compiler.py check --rules rules.json \
  --text "Report date: 12/30/2026." --scope reports --json
```

Exit code 0 means pass, 1 means violations (each one names the rule,
the pattern, and the matched text), 2 means bad input. Fix violations
by changing the candidate, not by weakening the rule — unless the user
says the rule itself is wrong, in which case recompile it with
`--replace` and a new source correction.

### 4. Run regressions after editing rules

```bash
python3 scripts/rule_compiler.py regress --rules rules.json
```

Every rule's `before` example must fail and its `after` example must
pass. If either flips, the rule edit broke the protection and the
command exits 1 naming the rule. Run this after any manual edit of a
rules file, and in CI if the rules file lives in a repo.

### 5. Keep the rule set healthy

```bash
python3 scripts/rule_compiler.py list --rules rules.json
python3 scripts/rule_compiler.py dedupe --rules rules.json          # report
python3 scripts/rule_compiler.py dedupe --rules rules.json --write  # remove
python3 scripts/rule_compiler.py conflicts --rules rules.json
```

`conflicts` flags rules that forbid what another requires, and
opposing always/never wording on shared trigger terms. A conflict is
a question for the user, not something to resolve silently: show both
rules with their source corrections and dates, and let the newer
correction win only with the user's say-so.

## Worked example

Correction received: "Dates in reports keep coming out as 12/30/2026.
Always write them as 2026-12-30."

Compiled rule (from `examples/rules.json`): trigger `report date`,
scope `reports`, forbid `\b\d{1,2}/\d{1,2}/\d{4}\b`, require
`\b\d{4}-\d{2}-\d{2}\b`, before `Report date: 12/30/2026, totals
attached.`, after `Report date: 2026-12-30, totals attached.`

Checking the shipped bad candidate fails with three violations across
the two example rules; checking the good candidate passes; `regress`
confirms both before examples still fail and both after examples still
pass. Real captured output is in `demo-run.md` in the source package.

## Honest limits

- **Pattern checks are heuristic.** A `forbid` pattern catches the
  recorded shape of a mistake, not every paraphrase of it. "As I
  mentioned in my previous message" sails past a rule against "per my
  last email". Treat a pass as "no known mistake shape found", never
  as proof the output is good.
- **No permanent memory is promised.** Rules live in a JSON file you
  keep. This skill does not write into any agent's long-term memory,
  and a rule only protects you when something actually runs `check`
  or loads the rules file. Wire it into your workflow; do not assume
  it watches on its own.
- Trigger matching is keyword-based. A candidate that avoids every
  trigger word will not fire `require` checks (forbidden patterns are
  still caught anywhere in scope).
- Conflict detection covers direct pattern clashes and simple
  always/never opposition. Two rules can contradict each other in
  meaning while sharing no keywords; that still needs a reader.
- The compiler extracts forbidden phrases from quoted text and simple
  negation shapes only. Anything subtler needs explicit `--forbid` /
  `--require` patterns from you.

## Troubleshooting

- **Exit code 2, "rule id already exists"** — the same correction was
  compiled before. That is the dedupe guard working. Use `--replace`
  only when the rule genuinely changed.
- **A rule never fires** — check the scope first (`--scope` filters
  out other scopes), then whether the candidate contains any trigger
  keyword, then whether an exception phrase is present. `check --json`
  reports applied and skipped rules with reasons.
- **A rule fires on innocent text** — the pattern is too broad. Anchor
  it with `\b`, add context words, or narrow the scope. Then run
  `regress` to confirm the original mistake is still caught.
- **"invalid regex"** — patterns are Python `re` syntax; escape
  literal dots and slashes are fine unescaped. Test the pattern
  against the before example before recompiling.
- **Regression says `manual-review`** — no pattern could be derived.
  Add `--forbid`/`--require` if the correction has a concrete shape,
  or accept manual review and keep the before/after examples sharp.

## Permissions

Declared tools: terminal, file read, file write. The script reads only
the correction, rules, and candidate files you name, and writes only
the rules file named by `--out` (or the same file for
`dedupe --write`). No network, no subprocesses, no environment access.
