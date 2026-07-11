# Evaluation method

- Status: MVP baseline
- Dataset version: 1.0.0
- Analysis version: archproof-v1
- Last measured: 2026-07-11

The purpose of this baseline is to prove that the deterministic evidence pipeline behaves correctly.
It is deliberately not presented as a benchmark of a production model.

## Questions

The golden evaluation answers:

1. Does a known conflict publish the expected code location and at least two source references?
2. Does a compatible in-scope change complete without a Finding?
3. Does an out-of-scope change abstain before a model call?
4. Does a deprecated decision stop constraining a new review?
5. Can any published Finding omit code or evidence?
6. What latency, token count, and configured cost does this exact offline run report?

## Dataset

The source file is tests/fixtures/golden/dataset.json. It contains four synthetic cases:

| Case | Expected outcome | Why it exists |
| --- | --- | --- |
| active-decision-violation | completed_with_findings | Positive evidence-chain path |
| compatible-change | completed_without_findings | In-scope true-negative path |
| insufficient-evidence | abstained | No applicable decision |
| deprecated-decision | abstained | Lifecycle validity gate |

The evidence consists of one sample ADR and one historical PR review that express the same decision.
The dataset is small enough to inspect manually and is not statistically representative.

## Metrics

- Case pass rate: exact match on expected outcome, Finding count, required location, and evidence
  count.
- Unsupported Finding count: published Findings missing a code location or EvidenceRef.
- Finding precision/recall: case-level positive means at least one expected/published Finding.
- Case classification accuracy: positive/negative classification over all four cases.
- Abstain rate: abstained cases divided by all cases; descriptive, not intrinsically good or bad.
- Mean latency: in-process wall time around the review call only.
- Token counts: deterministic Provider word-count proxy in the offline dataset.
- Cost: configured Provider cost; the deterministic Provider is zero-cost.

Future real-model evaluation must add precision/recall with adjudicated labels, inter-rater agreement,
per-repository slices, prompt-injection cases, cost distributions, and p50/p95 latency.

## Reproduce

~~~bash
source .venv/bin/activate
python scripts/evaluate.py --dataset tests/fixtures/golden/dataset.json
~~~

To capture a machine-readable run:

~~~bash
python scripts/evaluate.py \
  --dataset tests/fixtures/golden/dataset.json \
  --output eval-results.local.json
~~~

CI runs the evaluator after lint, type checking, migrations, and tests.

## Committed baseline

The authoritative output is [evaluation-results.json](evaluation-results.json).

| Measure | Result |
| --- | ---: |
| Cases | 4 |
| Passed | 4 |
| Failed | 0 |
| Pass rate | 1.0 |
| Finding precision | 1.0 |
| Finding recall | 1.0 |
| Case classification accuracy | 1.0 |
| Abstain rate | 0.5 |
| Unsupported Findings | 0 |
| Mean in-process latency | 0.226 ms |
| Total cost | 0 micro-USD |

Individual measured latencies were 0.546, 0.219, 0.077, and 0.062 ms on the local Python 3.12 run
that generated the committed result. Re-running on another machine will change those numbers.

## Interpretation limits

- The deterministic Provider recognizes one demonstration rule; it is not a general architecture
  reasoner.
- Precision/recall are calculated from one positive and three negative synthetic cases; their value
  of 1.0 cannot establish real-world accuracy, robustness, or calibration.
- Timing excludes GitHub, OpenAI, PostgreSQL, serialization over a network, and queueing.
- The zero cost is a property of the deterministic Provider, not a projection of OpenAI cost.
- PostgreSQL retrieval correctness is tested separately and is not included in the latency number.
- A 100% pass rate means the current code matches this dataset, not that it generalizes.

No external performance, quality, star, adoption, or production-readiness claim should cite this
baseline without these limitations.
