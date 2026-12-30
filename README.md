# Correction-to-Rule Compiler

[![CI](https://github.com/arghhub666/correction-to-rule-compiler/actions/workflows/ci.yml/badge.svg)](https://github.com/arghhub666/correction-to-rule-compiler/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Python stdlib only](https://img.shields.io/badge/python-stdlib%20only-3776AB)
![Price: Free](https://img.shields.io/badge/price-free-brightgreen)
![Tests: 40 passing](https://img.shields.io/badge/tests-40%20passing-brightgreen)

![Correction-to-Rule Compiler cover](graphics/01-cover.png)

You corrected your agent once. Then the same phrase, date format, or
formatting slip came back, and you corrected it again. This skill
treats a correction the way engineering treats a bug report: compile
it into a standing rule, and attach a regression test that fails if
the mistake returns.

Free skill, full mirror: this repository contains the complete
package, identical in substance to the marketplace listing. Nothing
is held back for a paid tier.

## The rule record

Every compiled rule carries an explicit format you can audit:

| Field | Meaning |
|---|---|
| `id` | Stable handle for citing or replacing one rule |
| `trigger` | The situation the rule applies to |
| `rule` | The standing instruction, written to outlive the chat |
| `scope` | Where it applies (`client-email`, `reports`, `global`) |
| `exceptions` | Phrases marking a legitimate exception |
| `source_correction` | Your own words, kept verbatim |
| `date` | When the correction was made |
| `checks` | `forbid` / `require` regex patterns |
| `before` / `after` | The mistake and the fix, as regression examples |

![Every rule is a record you can audit](graphics/02-rule-record.png)

## Quick start

```bash
# Compile a correction into a standing rule
python3 scripts/rule_compiler.py compile \
  --text 'Stop saying "per my last email" in client messages.' \
  --trigger "client email follow-up" --scope client-email \
  --before "Hi team, per my last email, the invoice is still unpaid." \
  --after "Hi team, a quick note that the invoice is still unpaid." \
  --out rules.json

# Check a draft against every recorded rule (exit 1 = violations)
python3 scripts/rule_compiler.py check --rules rules.json --candidate draft.txt

# Prove every before example still fails and every after still passes
python3 scripts/rule_compiler.py regress --rules rules.json

# Keep the rule set healthy
python3 scripts/rule_compiler.py list --rules rules.json
python3 scripts/rule_compiler.py dedupe --rules rules.json
python3 scripts/rule_compiler.py conflicts --rules rules.json
```

Every command supports `--json`. Exit codes: 0 pass/clean, 1
violations (or duplicates, conflicts, broken regressions), 2 bad
input.

![The mistake must keep failing](graphics/03-regression.png)

## Honest limits

- **Pattern checks are heuristic.** They catch the recorded shape of
  a mistake, not every paraphrase. A pass means "no known mistake
  shape found", never proof the output is good.
- **No permanent-memory promise.** Rules live in a JSON file you
  keep. They protect you only when `check` actually runs or the
  rules file is loaded into your agent's context.
- Corrections with no concrete pattern ("be warmer in tone") compile
  as manual-review rules with before/after examples, not invented
  regexes.
- Trigger matching is keyword-based; conflict detection covers
  direct pattern clashes and simple always/never opposition.

Built in open SKILL.md format; adaptable to Claude, ChatGPT, Cursor,
Codex, Gemini, Copilot, Windsurf and other SKILL.md agents that can
run Python; tested locally with Python stdlib script.

## Package contents

- `SKILL.md` — when to use it, workflow, worked example, limits
- `scripts/rule_compiler.py` — the compiler/checker (stdlib only)
- `references/` — rule design notes and a pattern cookbook
- `examples/` — two worked corrections, compiled rules, good/bad candidates
- `tests/run_tests.py` — 40 checks, all passing locally

## Permissions

Terminal, file read, file write — only the files you point it at.
No network, no subprocesses.

## License

MIT. See `LICENSE`.

## Agensi

Listed on Agensi: https://agensi.io/skills/correction-to-rule-compiler (pending review at the time of publishing; the page goes live once approved).
