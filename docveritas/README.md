# DocVeritas

**Docs as code. Knowledge as infrastructure.**

DocVeritas is a local-first, vendor-neutral documentation verification and retrieval evaluation toolkit. Version 0.2.0 is an alpha reference implementation, not a universal certification system. No AI service or network access is required during scans. Two runtime dependencies (pypdf and defusedxml) provide local PDF and protected XML parsing.

## Quick start

Python 3.10+ is the intended supported range. The local release was tested on Linux/Python 3.13.5; the cross-platform GitHub Actions matrix is included but has not run remotely.

From the project directory, install the dependencies in a virtual environment:

```bash
python -m pip install .
python -m docveritas --version
python -m unittest discover -s tests -v
python -m docveritas check examples --evidence examples/evidence.json
python -m docveritas retrieve examples/docs --dataset examples/queries.json -k 1
```

The installation may require package downloads; subsequent scans run locally.

## CLI

```bash
python -m docveritas check path/to/docs --output report.json
python -m docveritas snapshot path/to/docs --output baseline.json
python -m docveritas drift path/to/docs --baseline baseline.json
python -m docveritas retrieve path/to/docs --dataset queries.json -k 3
```

Keep generated reports, baselines and query datasets outside the scanned directory, so they do not become part of the corpus. `check` exits 0 for a passing scan with executed checks, 1 for findings, and 2 for no checks, incomplete extraction or input errors. `drift` exits 1 if files changed. A successful retrieval run returns 0 regardless of metric values; consumers can apply their own thresholds. All reports are JSON. Plain text files should be UTF-8; each input is capped at 2 MB. DOCX expansion is capped at 20 MB and 2,000 ZIP members; PDFs at 300 pages; extracted text at 4 million characters. These bounds are not a security sandbox. Hidden directories, common build directories and symlinked documents are skipped.

## What is measured

| Check | Evidence | Limitation |
|---|---|---|
| Local links | Filesystem target exists | Static Markdown inline links and HTML href/src; no external URL requests or generated site routing |
| Anchors | Markdown heading or HTML id | Approximate GitHub-style slugs; not a full Markdown/MDX parser |
| Python snippets | AST parses | Does not execute snippets or verify imports, outputs or runtime behavior |
| JSON/OpenAPI | JSON parses; OpenAPI info and paths are objects | Not full schema validation; YAML is unsupported |
| Literal evidence | Declared claim and source strings are both present | Not semantic entailment or proof of truth; author must choose valid evidence |
| Drift | SHA-256 hashes differ from saved manifest | Detects content changes, not whether the documentation is stale or incorrect |
| Retrieval | Labeled queries; recall, precision, reciprocal rank | Whole-document lexical term overlap baseline, not embeddings or answer-generation evaluation |

Markdown, MDX, HTML, plain text, RST and JSON are ingested. TXT/RST are indexed and hashed; they do not have format-specific validation in this release. PDF, DOCX, XML, DITA topics and DITA maps are now supported by the structured-format handlers below. Native SaaS connectors are not implemented. No claims about completeness, accessibility, readability, localization quality, factual correctness or overall quality are inferred from a passing report. There is deliberately no arbitrary 100-point score.

## Structured formats (v0.2.0)

| Format | Implemented | Not verified |
|---|---|---|
| PDF | Text-layer extraction, parse checks, page-level missing-text warnings, retrieval and file hashing | OCR, visual layout, PDF accessibility, PDF hyperlinks |
| DOCX | Main-body text including tables, ZIP/XML parse checks, bookmark links and main-document package relationships | Headers, footers, tracked-change semantics, layout, full OOXML conformance |
| XML | Safe well-formedness parsing, text extraction, IDs, local href/xlink targets | XSD/DTD schema validity, xml:base resolution |
| DITA/DITAMAP | Topic and map ingestion, topic-scoped IDs, local href/conref/conrefend targets, relative topic fragments | DITA-OT builds, keyspace resolution, specialization and schema validation, profiling |

All four formats participate in retrieval, SHA-256 drift detection and literal claim checks when their text is extractable. Malformed inputs produce explicit findings. A PDF page without a text layer produces an incomplete scan (exit 2). External URLs, DITA keys and other skipped references are counted rather than claimed verified. DITA DOCTYPE declarations are accepted without loading external DTDs; entity definitions are rejected. Document-level findings use line 1 for structured formats; this is not a physical page or source-line locator. The test suite uses synthetic fixtures; broader real-world corpus and cross-platform validation remain pending.

## Source evidence

An evidence manifest contains explicit claim/source pairs. Paths are relative to the scan root:

```json
{"claims":[{"document":"docs/index.md","claim":"The default timeout is 30 seconds.","source":"source/settings.py","evidence":"DEFAULT_TIMEOUT_SECONDS = 30"}]}
```

See `examples/evidence.json` for a runnable fixture. Changing the source constant from 30 to 40 makes the check fail. Review the semantic connection between the literal strings separately.

## Extending the connector layer

```python
from docveritas.core import Document, Connector, retrieval_eval, snapshot
import hashlib

class ExportConnector:
    def documents(self):
        raw = b"# Authentication\nUse a bearer token."
        yield Document("auth.md", raw.decode("utf-8"), hashlib.sha256(raw).hexdigest())

connector = ExportConnector()
print(snapshot(connector))
print(retrieval_eval(connector, [{"query": "bearer token", "relevant": ["auth.md"]}], 1))
```

The core supports connector-provided documents for indexing and snapshots. For filesystem-dependent link and literal-evidence checks, materialize connector content into a local directory first, preserving relative paths and verifying export permissions. Native Confluence, Zendesk, Git hosting and CCMS adapters are future work. No vendor credentials are required or stored in this release.

## CI integration

The included `.github/workflows/verify.yml` installs dependencies and runs tests and the example scans on Linux, macOS and Windows using Python 3.10 and 3.13. For a project with a local docs tree, install with `python -m pip install .` and run `python -m docveritas check docs` in a CI job after checking out its repository. Review findings before turning on a blocking gate.

## Security and privacy

Local-only by default; no telemetry and no network requests. Snippets are parsed, not executed. Do not scan untrusted repositories as a privileged user; resource exhaustion and parser limitations remain possible. Reports can contain sensitive filenames and URLs. Run with read-only input permissions when possible and keep reports internal. Use only authorized exports and synthetic or public data for public benchmarks.

## Roadmap

1. Harden parsers, add explicit check coverage metrics and expand adversarial test fixtures.
2. Add source adapters and API/schema-to-document contracts; implement isolated, opt-in execution testing.
3. Add version-aware dependency mapping, knowledge graphs and semantic documentation drift.
4. Add independently labeled RAG/answer evaluation datasets, multilingual checks and calibrated quality measurement.
5. Add MCP/REST interfaces and optional governed agents; validate cross-platform deployments and obtain external review.

Project name and licensing are provisional. No trademark clearance, package-registry reservation, production security audit, hosted deployment or public GitHub publication has been completed. Choose an appropriate license before distributing the project publicly.
