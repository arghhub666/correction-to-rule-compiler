# Pattern cookbook

Patterns are Python `re` syntax, matched case-insensitively. Prefer
the narrowest pattern that still catches the recorded mistake, and
prove it with `regress` after every change.

## Banned phrase, with spelling variants

```text
per my last (email|message|note)
```

Alternation catches the family without banning the word "email"
everywhere.

## Word boundaries stop substring accidents

```text
\bURGENT\b
```

Without `\b`, a rule against "cat" fires on "category". Anchor short
patterns almost always.

## Date shapes

```text
forbid:  \b\d{1,2}/\d{1,2}/\d{4}\b        (12/30/2026)
require: \b\d{4}-\d{2}-\d{2}\b            (2026-12-30)
forbid:  \b\d{1,2}\.\d{1,2}\.\d{4}\b      (30.12.2026)
```

Note the escaped dots. An unescaped `.` matches any character, so
`30x12x2026` would also match — harmless here, confusing elsewhere.

## Currency and number formats

```text
forbid:  \$\d+\.\d{2}\b                  ($49.00 when house style is $49)
require: \bUSD \d{1,3}(,\d{3})*\b        (USD 1,250)
```

## Required sign-off or footer

```text
require: (?m)^Best regards,$
```

`(?m)` makes `^` and `$` match line starts and ends inside a longer
candidate. The trigger should contain a word the message always has,
such as "email", or the require check will not fire.

## Placeholder leftovers

```text
forbid: \[(name|date|amount|TODO|TBD)\]
forbid: \{\{[^}]+\}\}
```

Catches template slots that survived into a draft meant for sending.

## Overclaim words

```text
forbid: \b(guaranteed|risk-free|best in class|revolutionary)\b
```

Useful when a correction bans hype language. Expect false positives in
quoted or negated sentences ("not guaranteed") — that is what
exceptions and human review are for.

## What patterns cannot do

- Tone, warmth, clarity, and correctness have no reliable regex. Those
  rules compile as `manual` regressions with sharp before/after
  examples for a reader to judge against.
- Negation flips meaning: "never say X" inside a candidate about the
  rule itself will match a forbid pattern for X. Scope such rules
  away from meta-discussion, or add an exception phrase.
- Unicode lookalikes and deliberate obfuscation are out of scope. This
  is a guardrail against repeat mistakes, not an adversary filter.
