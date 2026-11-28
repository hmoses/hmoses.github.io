# Python Documentation & AI Output Evaluator

A small, inspectable documentation-engineering portfolio project using Python 3.10+ and the standard library. It demonstrates how to turn editorial requirements and source-grounded AI answer expectations into reproducible release checks.

## Why this matters

Documentation is a quality-controlled engineering input: incomplete prerequisites, broken code snippets, and unsupported AI answers can undermine developer onboarding and retrieval workflows. The evaluator translates explicit acceptance criteria into machine-readable findings before publishing.

| Layer | Checks |
| --- | --- |
| Content structure | One H1, no skipped heading levels, required sections |
| Content policy | Required terminology in prose |
| Code examples | Python AST syntax checks; never executes snippets |
| Evidence | Citation IDs and exact evidence spans against a source manifest |
| Answer evaluation | Exact normalized expected-claim precision and recall |
| Delivery | JSON report, individual findings and fail-closed release gate for failed checks |

## Run locally

```bash
git clone https://github.com/hmoses/hmoses.github.io.git
cd hmoses.github.io/doc-evaluator
python3 -m unittest -v
python3 evaluator.py --demo good
python3 evaluator.py --demo bad
```

The good case is designed to pass; the bad case intentionally omits verification, breaks a Python example, cites an unknown source and changes a token lifetime from 60 to 120 minutes. The bad case intentionally exits 1. These are synthetic examples, not employer data.

For your own input, export a case and edit its fields:

```bash
python3 -c 'import json; from evaluator import demo; print(json.dumps(demo(), indent=2))' > case.json
python3 evaluator.py --case case.json --output report.json
```

The case includes id, markdown, required_sections, required_terms, sources (ID-to-text mapping), expected_claims, and answer.claims (text, source_id, evidence).

Exit codes: 0 = all checks pass; 1 = at least one check fails; 2 = invalid input or I/O failure. The score is the percentage of individual checks that pass, not a probability of correctness.

## Engineering decisions and limitations

Deterministic rules are cheap, repeatable and auditable; no model API or credentials are required. The Markdown checks cover a deliberately limited subset, not full CommonMark/MDX parsing. Exact match evaluation can miss valid paraphrases and cannot establish semantic entailment. Citation presence does not establish factual accuracy. Python AST parsing does not test runtime behavior. Human review remains necessary. This is a standalone portfolio demonstration, not a claim of production deployment or an employer system.

## Related work

The approach relates to documentation automation, developer content, retrieval-ready knowledge and testable release criteria. See the [documentation engineering portfolio](https://hmoses.github.io/anthropic-docs-lead.html#work) and [Python for Documentation Engineers](https://hmoses.github.io/python-for-doc-engineers.html).

