"""Local documentation and AI answer quality gate. Python 3.10+, standard library."""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

def evaluate(case):
    checks = []
    def add(name, ok, detail):
        checks.append(dict(check=name, passed=bool(ok), detail=detail))
    doc = case["markdown"]
    pattern = r"(?ms)^ {0,3}(\x60{3,}|~{3,})[ \t]*([^\n]*)\n(.*?)^ {0,3}\1[ \t]*$"
    fences = re.findall(pattern, doc)
    prose = re.sub(pattern, "", doc)
    headings = [(len(m[1]), m[2].strip().casefold()) for m in re.finditer(r"(?m)^ {0,3}(#{1,6})[ \t]+(.+)$", prose)]
    add("structure", headings and headings[0][0] == 1 and sum(n == 1 for n, _ in headings) == 1 and all(b[0] <= a[0]+1 for a,b in zip(headings,headings[1:])), "Single H1 and no skipped heading levels")
    for section in case["required_sections"]:
        add("section:"+section, section.casefold() in {h for _,h in headings}, "Required heading")
    for term in case["required_terms"]:
        add("term:"+term, term.casefold() in prose.casefold(), "Required terminology in prose")
    for i, (_, lang, snippet) in enumerate(fences, 1):
        if lang.strip().lower() in ("python","py","python3"):
            try:
                ast.parse(snippet)
                add(f"python:{i}", True, "Syntax valid; code not executed")
            except SyntaxError as e:
                add(f"python:{i}", False, f"Syntax error at snippet line {e.lineno}")
    sources = case["sources"]
    for sid in re.findall(r"\[source:([A-Za-z0-9_.-]+)\]", prose):
        add("citation:"+sid, sid in sources, "Source ID resolves")
    norm = lambda s: " ".join(s.casefold().split())
    claims = case["answer"]["claims"]
    for i, claim in enumerate(claims, 1):
        sid = claim["source_id"]
        evidence = norm(claim["evidence"])
        add(f"evidence:{i}", sid in sources and bool(evidence) and evidence in norm(sources.get(sid,"")), f"Exact evidence span in {sid}")
    predicted = {norm(c["text"]) for c in claims}
    expected = {norm(c) for c in case["expected_claims"]}
    for claim in sorted(expected):
        add("expected:"+claim, claim in predicted, "Expected normalized claim")
    for claim in sorted(predicted-expected):
        add("unexpected:"+claim, False, "Unexpected claim; review required")
    tp = len(predicted & expected)
    precision = tp/len(predicted) if predicted else float(not expected)
    recall = tp/len(expected) if expected else 1.0
    passed = sum(c["passed"] for c in checks)
    return dict(schema_version=1, case_id=case["id"], score=round(100*passed/len(checks),2), passed=passed, total=len(checks), release_gate=passed==len(checks), metrics=dict(claim_precision=round(precision,4),claim_recall=round(recall,4)), checks=checks)

def demo(bad=False):
    doc = """# Configure a service token

## Prerequisites
Use a read-only service account.

## Procedure
Set token lifetime to 60 minutes. [source:token-policy]

~~~python
from datetime import timedelta
ttl = timedelta(minutes=60)
~~~

## Verification
Confirm expiration after 60 minutes.

## Troubleshooting
If access is denied, check service account permissions.
"""
    claim = "Token lifetime is 60 minutes."
    case = dict(id="token-bad" if bad else "token-good", markdown=doc, required_sections=["Prerequisites","Procedure","Verification","Troubleshooting"],required_terms=["read-only","60 minutes"],sources={"token-policy":"Token lifetime is 60 minutes. Service accounts require read-only permission."},expected_claims=[claim],answer={"claims":[dict(text=claim,source_id="token-policy",evidence=claim)]})
    if bad:
        case["markdown"] = doc.replace("## Verification\nConfirm expiration after 60 minutes.\n","").replace("timedelta(minutes=60)","timedelta(minutes=)").replace("[source:token-policy]","[source:unknown]")
        case["answer"]["claims"] = [dict(text="Token lifetime is 120 minutes.",source_id="token-policy",evidence="Token lifetime is 120 minutes.")]
    return case

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--case",type=Path)
    group.add_argument("--demo",choices=["good","bad"])
    parser.add_argument("--output",type=Path)
    args = parser.parse_args(argv)
    try:
        case = json.loads(args.case.read_text(encoding="utf-8")) if args.case else demo(args.demo=="bad")
        report = evaluate(case)
        result = json.dumps(report,indent=2,ensure_ascii=False)+"\n"
        if args.output:
            args.output.write_text(result,encoding="utf-8")
        else:
            print(result,end="")
        return 0 if report["release_gate"] else 1
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as e:
        print(f"Invalid case or I/O error: {e}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
