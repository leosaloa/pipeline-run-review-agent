# Pipeline Run Review Agent

A scheduler can finish successfully while the output fails validation.
This offline reviewer reads one synthetic run and explains whether the
available evidence supports a pass. The example pipeline copies rows
one-to-one. Filtering or aggregation would need a different count rule.

## Reproduce the review

Run from the repository root with Python 3.12 (tested on 3.12.16).
Only the standard library is required.

```sh
python3 review.py examples/conflict.json
python3 review.py examples/missing.json
python3 review.py examples/healthy.json
python3 review.py examples/mismatch.json
python3 review.py examples/invalid.json
```

| Example | Result | Evidence |
| --- | --- | --- |
| conflict | FAILED | Validation failed despite scheduler success and equal counts |
| missing | UNKNOWN | No output_rows observation |
| healthy | PASS | Validation passed and both counts are 24 |
| mismatch | FAILED | 24 input rows and 23 output rows despite a validation pass |
| invalid | Exit 2 | Negative output_rows |

Run the logic and CLI tests with `python3 -m unittest -v`.

## Contracts and decision order

1. **Extract** reads a UTF-8 JSON object with mandatory `schema` equal to
   `run/v1`. Duplicate and unexpected keys are errors. Each field below
   is required for PASS. Absent or null values become explicit nulls.
   Invalid values cause a diagnostic on stderr and exit 2 without a report.
2. **Validate** gives priority to explicit validation failure or unequal
   observed counts (FAILED). Otherwise any missing evidence or a failed
   orchestrator leaves the output UNKNOWN. Only a complete, consistent
   record with both positive statuses earns PASS. Two observed zeroes
   satisfy count equality. Equal counts alone cannot establish correctness.
3. **Report** emits a `review/v1` JSON object to stdout. Exit 0 means
   a review was produced. Consumers must read `outcome` for the verdict.

| Evidence key | Accepted non-null value |
| --- | --- |
| run_id | 1–64 ASCII letters, digits, underscores or hyphens |
| orchestrator | SUCCEEDED or FAILED |
| validation | PASS or FAILED |
| input_rows, output_rows | JSON integers from 0 through 9223372036854775807 |

The report includes `schema`, `outcome`, normalized `evidence`, a
`missing` array of field names, a `findings` array of codes and a
`recommendations` array of reading suggestions. Codes are
`validation_failed`, `row_mismatch`, `orchestrator_failed` and
`success_conflict` (scheduler success with a failed result).
See the [sample report](conflict.review.json).

## Scope

All examples are synthetic. The reviewer trusts the supplied observations.
It cannot verify their origin, inspect actual row content or infer timing.
It reads a local file and prints its review. No raw log processing, shell
actions, job triggers, network services, Databricks connection or LLM.
