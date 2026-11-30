from __future__ import annotations
import ast
import hashlib
import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Protocol
from .formats import STRUCTURED, Extracted, extract
from urllib.parse import unquote, urlsplit

SUPPORTED = {'.md', '.mdx', '.rst', '.txt', '.html', '.htm', '.json'} | STRUCTURED
SKIP = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', 'build', 'dist'}
FENCES = re.compile(r'^ {0,3}(`{3,}|~{3,})([^\n]*)\n(.*?)^ {0,3}\1[ \t]*$', re.M | re.S)
LINK = re.compile(r'!?\[[^\]\n]*\]\(\s*(?:<([^>\n]+)>|([^\s)]+))(?:\s+"[^"\n]*")?\s*\)')
HEAD = re.compile(r'^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$', re.M)
TOKEN = re.compile(r'[^\W_]+', re.UNICODE)
MAX_BYTES = 2_000_000

@dataclass(frozen=True)
class Document:
    path: str
    text: str
    sha256: str
    extracted: Extracted | None = None

@dataclass(frozen=True)
class Finding:
    check: str
    path: str
    line: int
    severity: str
    message: str

class Connector(Protocol):
    def documents(self) -> Iterable[Document]: ...

class LocalConnector:
    def __init__(self, root: Path):
        self.root = root.resolve()
        if not self.root.is_dir(): raise ValueError('root must be a directory')
    def documents(self):
        for path in sorted(self.root.rglob('*')):
            rel = path.relative_to(self.root)
            if any(p in SKIP or p.startswith('.') for p in rel.parts): continue
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in SUPPORTED: continue
            if any(p.is_symlink() for p in path.parents if p != self.root and self.root in p.parents): continue
            if path.stat().st_size > MAX_BYTES: raise ValueError(f'{rel}: exceeds {MAX_BYTES} bytes')
            data = path.read_bytes()
            ext = path.suffix.lower()
            parsed = extract(data, ext) if ext in STRUCTURED else None
            yield Document(rel.as_posix(), parsed.text if parsed else data.decode('utf-8'), hashlib.sha256(data).hexdigest(), parsed)

class HTMLContent(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.ids = set(); self.links = []; self.words = []; self.hidden = 0
        self.feed(text); self.close()
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'style'): self.hidden += 1
        if a.get('id'): self.ids.add(a['id'])
        if tag == 'a' and a.get('name'): self.ids.add(a['name'])
        for attr in ('href', 'src'):
            if a.get(attr): self.links.append((a[attr], self.getpos()[0]))
    def handle_endtag(self, tag):
        if tag in ('script', 'style'): self.hidden = max(0, self.hidden-1)
    def handle_data(self, data):
        if not self.hidden: self.words.append(data)

def blank_fences(s):
    return FENCES.sub(lambda m: '\n' * m.group().count('\n'), s)

def slug(s):
    return re.sub(r'[^\w\- ]', '', s.lower()).replace(' ', '-')

def anchors(doc):
    if doc.extracted is not None: return doc.extracted.anchors
    if Path(doc.path).suffix.lower() in ('.html','.htm'): return HTMLContent(doc.text).ids
    found = set(); counts = Counter()
    for h in HEAD.findall(blank_fences(doc.text)):
        base = slug(h); n = counts[base]; counts[base] += 1
        found.add(base if n == 0 else f'{base}-{n}')
    return found

def check(root: Path, connector: Connector | None = None, evidence: dict | None = None):
    root = root.resolve(); docs = list((connector or LocalConnector(root)).documents())
    by_path = {d.path: d for d in docs}; findings = []; counts = Counter()
    def issue(kind, path, line, message, severity='error'):
        findings.append(Finding(kind, path, line, severity, message))
    for d in docs:
        ext = Path(d.path).suffix.lower(); clean = blank_fences(d.text)
        if d.extracted is not None:
            counts['format_parse'] += 1
            counts['references_skipped'] += d.extracted.skipped
            for message in d.extracted.errors: issue('format_parse', d.path, 1, message)
            for message in d.extracted.warnings: issue('format_coverage', d.path, 1, message, 'warning')
            links = [(url, 1) for url in d.extracted.links]
        elif ext in ('.md', '.mdx'):
            counts['python_syntax'] += 0
            for m in FENCES.finditer(d.text):
                if m[2].strip().lower().split()[:1] not in (['python'], ['py']): continue
                counts['python_syntax'] += 1
                try: ast.parse(m[3])
                except SyntaxError as e: issue('python_syntax', d.path, d.text.count('\n',0,m.start())+1+(e.lineno or 1), e.msg)
            links = [(m[1] or m[2], clean.count('\n',0,m.start())+1) for m in LINK.finditer(clean)]
        elif ext in ('.html', '.htm'): links = HTMLContent(d.text).links
        else: links = []
        for url, line in links:
            try: u = urlsplit(url)
            except ValueError: issue('local_link', d.path, line, 'Malformed URL'); continue
            if u.scheme or u.netloc or url.startswith('//'): counts['external_skipped'] += 1; continue
            counts['local_link'] += 1
            raw = unquote(u.path)
            p = (root / raw.lstrip('/') if raw.startswith('/') else root / Path(d.path).parent / raw) if raw else root / d.path
            p = p.resolve()
            if not p.is_relative_to(root): issue('local_link', d.path, line, 'Link escapes scan root'); continue
            if not p.exists(): issue('local_link', d.path, line, f'Missing target: {url}'); continue
            target = by_path.get(p.relative_to(root).as_posix())
            if u.fragment and target and (Path(target.path).suffix.lower() in ('.md','.mdx','.html','.htm') or (target.extracted is not None and target.extracted.anchor_check)):
                counts['anchor'] += 1
                if unquote(u.fragment) not in anchors(target): issue('anchor', d.path, line, f'Missing anchor: {url}')
        if ext == '.json':
            counts['json'] += 1
            try: parsed = json.loads(d.text)
            except ValueError as e: issue('json', d.path, getattr(e,'lineno',1), 'Invalid JSON'); continue
            if isinstance(parsed, dict) and ('openapi' in parsed or 'swagger' in parsed):
                counts['openapi_shape'] += 1
                if not isinstance(parsed.get('info'),dict) or not isinstance(parsed.get('paths'),dict): issue('openapi_shape',d.path,1,'Expected info and paths objects')
    for item in (evidence or {}).get('claims', []):
        counts['literal_evidence'] += 1
        dp, sp = item['document'], item['source']; claim, proof = item['claim'], item['evidence']
        if not claim or not proof: raise ValueError('evidence and claim must be nonempty')
        source = (root / sp).resolve()
        if not source.is_relative_to(root): issue('literal_evidence',dp,1,'Source escapes scan root'); continue
        if dp not in by_path or claim not in by_path[dp].text: issue('literal_evidence',dp,1,'Declared claim absent from document')
        elif not source.is_file() or source.stat().st_size > MAX_BYTES or proof not in source.read_text(encoding='utf-8'): issue('literal_evidence',dp,1,'Declared source evidence absent or unreadable')
    findings.sort(key=lambda f:(f.path,f.line,f.check,f.message))
    return {'schema_version':1,'documents':len(docs),'checks':dict(sorted(counts.items())), 'errors':sum(f.severity=='error' for f in findings),'findings':[asdict(f) for f in findings], 'status':'fail' if any(f.severity=='error' for f in findings) else ('incomplete' if findings else ('pass' if docs and any(v for k,v in counts.items() if k!='external_skipped') else 'no_checks'))}

def snapshot(connector: Connector):
    return {'schema_version':1,'files':{d.path:d.sha256 for d in connector.documents()}}

def drift(old, new):
    a,b = old['files'],new['files']
    return {'added':sorted(b.keys()-a.keys()),'removed':sorted(a.keys()-b.keys()),'changed':sorted(k for k in a.keys() & b.keys() if a[k]!=b[k])}

def retrieval_eval(connector: Connector, dataset: list, k: int = 3):
    if k < 1 or not dataset: raise ValueError('k must be positive and dataset nonempty')
    docs = list(connector.documents())
    if any(d.extracted and d.extracted.errors for d in docs): raise ValueError('Corpus contains malformed structured documents; run check first')
    known = {d.path for d in docs}; results=[]
    index = {d.path:Counter(t.casefold() for t in TOKEN.findall(d.text)) for d in docs}
    for q in dataset:
        expected = set(q['relevant']); terms = set(t.casefold() for t in TOKEN.findall(q['query']))
        if not expected or not expected <= known or not terms: raise ValueError('query must have terms and known relevant paths')
        scores = [(sum(min(freq[t],3) for t in terms), path) for path,freq in index.items()]
        ranked = [p for s,p in sorted(scores,key=lambda x:(-x[0],x[1])) if s>0][:k]
        hits = len(expected.intersection(ranked)); rr = next((1/(i+1) for i,p in enumerate(ranked) if p in expected),0)
        results.append({'query':q['query'],'retrieved':ranked,'recall':hits/len(expected),'reciprocal_rank':rr,'precision':hits/k})
    return {'method':'lexical term overlap baseline','k':k,'queries':len(results),'recall_at_k':sum(r['recall'] for r in results)/len(results),'precision_at_k':sum(r['precision'] for r in results)/len(results),'mrr_at_k':sum(r['reciprocal_rank'] for r in results)/len(results),'results':results}
