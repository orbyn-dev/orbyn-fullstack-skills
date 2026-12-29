# Replay past product decisions

Use this when asked how well a proposed principle predicts team choices.
For ordinary retrospectives, use [reflection](../../reflect/SKILL.md) directly.

1. Before extracting principles, have an authorized evaluator reserve a mix
   of documented decisions from the agreed scope. Keep closely related changes
   together to avoid leaking the same choice into both sets. Freeze the case
   list, label definitions, dated source references and answer key privately.
   Exclude ambiguous outcomes up front. A closed ticket alone proves no choice.
2. Give a fresh reviewer only opaque IDs, evidence available at decision time,
   candidate principles and applicable goals. Hide the key, subsequent changes,
   revealing links and prior discussion of the verdict. If isolation is uncertain,
   label the exercise exploratory. Use synthetic examples for public artifacts.
3. Freeze predictions and short reasons before revealing any score. Use
   `build` for proceeding, `reject` for declining and `defer` for a deliberate
   postponement. Predict `abstain` when evidence is insufficient. Have the
   evaluator compare the files offline. Keep real inputs and outputs in
   approved private storage.
4. Report matches over **all** cases, mismatches, abstentions, sampling limits
   and the principle revision. Investigate misses against original evidence.
   Distinguish a changed goal, missing fact or valid exception from a weak rule.
   Propose corrections for owner approval. Once used for tuning, retire those
   cases to development and evaluate on new unseen choices. Even perfect
   agreement on five examples neither proves future reliability nor grants
   permission to act, save preferences or change policy.

## Synthetic calculation

From the library root, use separate headerless UTF-8 CSV files with one
`id,choice` per case. IDs use ASCII letters, digits, hyphens or underscores.

```sh
(
  dir=$(mktemp -d) || exit 1
  printf '%s\n' a,build b,reject c,defer d,build > "$dir/key.csv"
  printf '%s\n' c,abstain b,build a,build d,build > "$dir/predictions.csv"
  python3 skills/orbyn-skill-creator/scripts/score_decisions.py "$dir/key.csv" "$dir/predictions.csv"
)
```

Expect two of four matches (0.5), mismatch `b` and abstention `c`. Invalid
labels, empty inputs, duplicate IDs or differing case sets fail without a score.
Exit zero means the comparison ran. The helper cannot verify blindness,
provenance or whether the historical choices were good decisions.
