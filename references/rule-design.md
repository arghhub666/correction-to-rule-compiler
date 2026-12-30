# Designing rules that survive contact with real drafts

A rule is only as good as its trigger, scope, and examples. This note
collects the judgment calls the compiler cannot make for you.

## Write the rule for a stranger

The `rule` field will be read months later, possibly by a different
agent with none of the original context. "Don't do that again" is a
mood, not a rule. Name the situation, the banned or required thing,
and the preferred alternative:

- Weak: "Never write dates like that."
- Strong: "In reports, write every date in ISO form YYYY-MM-DD."

Keep the user's exact words in `source_correction` for audit; the
`rule` field is your clear restatement. If the two ever disagree, the
source correction wins and the rule gets recompiled.

## Triggers: situations, not topics

A trigger describes when the rule applies, in words likely to appear
in the candidate itself, because trigger keywords gate `require`
checks. "report date" works because drafts that need the rule tend to
contain "report" or "date". A trigger like "formatting preferences"
matches almost nothing and quietly disables the rule.

Test a trigger against the before example: if the before text contains
no trigger keyword, a `require` check would not have fired on the
original mistake. Fix the trigger, not the example.

## Scope narrowly, widen deliberately

Default scope is `global`, which is right for "never invent a
statistic" and wrong for "no exclamation marks" (fine in a birthday
message, not in a subject line). When a correction arrives inside a
specific task, scope it to that task type first. Widening later is one
recompile; discovering an over-broad rule has been blocking good
output is a debugging session.

## Exceptions are part of the rule, not loopholes

Record the exception at compile time, in the user's terms: "unless
the server is down", "internal drafts are fine". An exception phrase
in the candidate skips the rule and the skip is reported in
`check --json`, so exceptions stay visible instead of becoming silent
bypasses. If an exception starts appearing in most candidates, the
rule is probably scoped wrong.

## Before/after examples carry the regression

Pick the smallest real snippet that shows the mistake and its fix.
Real snippets beat invented ones: they contain the exact phrasing,
formatting, and context the pattern must handle. Trim personal data
out of examples before storing them; the shape matters, not the
names.

When a paraphrase slips past a pattern, do not just widen the regex.
Add the slipped text as a second rule or extend the pattern, then run
`regress` to prove the original before example still fails. Every
escape is a new test case; treat it that way.

## Retiring rules

Rules age. Preferences change, projects end, a banned phrase becomes
house style. Review by `date`: anything older than your review cycle
gets confirmed, updated with `--replace` and a fresh source
correction, or deleted from the rules file. Deleting is honest;
leaving a zombie rule that everyone routes around is not.

## Conflict etiquette

When `conflicts` flags two rules, present both with source
corrections and dates. The newer correction usually wins, but "usually"
is the user's call. Never merge two contradictory rules into a vague
compromise that satisfies neither regression.
