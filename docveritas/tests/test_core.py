import json
import tempfile
import unittest
from pathlib import Path
from docveritas.core import LocalConnector, check, snapshot, drift, retrieval_eval
from docveritas.cli import main
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
    def put(self,p,s):
        f=self.root/p; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(s,encoding='utf-8'); return f
    def test_valid(self):
        self.put('a.md','# Intro\n[here](b.md#setup)\n```python\nprint(1)\n```\n'); self.put('b.md','# Setup\n')
        r=check(self.root); self.assertEqual(r['status'],'pass'); self.assertEqual(r['checks']['python_syntax'],1)
    def test_broken_link(self):
        self.put('a.md','[x](missing.md)'); self.assertEqual(check(self.root)['findings'][0]['check'],'local_link')
    def test_broken_anchor(self):
        self.put('a.md','# Intro\n[x](#missing)'); self.assertEqual(check(self.root)['findings'][0]['check'],'anchor')
    def test_python_error(self):
        self.put('a.md','```python\nif :\n```\n'); self.assertEqual(check(self.root)['errors'],1)
    def test_does_not_execute(self):
        self.put('a.md','```python\nraise RuntimeError("must not run")\n```\n'); self.assertEqual(check(self.root)['status'],'pass')
    def test_external_skipped(self):
        self.put('a.md','[x](https://example.com)'); self.assertEqual(check(self.root)['status'],'no_checks')
    def test_fence_links_ignored(self):
        self.put('a.md','```text\n[x](missing.md)\n```\n'); self.assertEqual(check(self.root)['errors'],0)
    def test_html(self):
        self.put('a.html','<a href="#x">x</a><h1 id="x">heading</h1>'); self.assertEqual(check(self.root)['status'],'pass')
    def test_json_invalid(self):
        self.put('a.json','{'); self.assertEqual(check(self.root)['errors'],1)
    def test_openapi_shape(self):
        self.put('a.json','{"openapi":"3.1.0"}'); self.assertEqual(check(self.root)['findings'][0]['check'],'openapi_shape')
    def test_escape(self):
        self.put('a.md','[x](../../secret.txt)'); self.assertEqual(check(self.root)['errors'],1)
    def test_literal_evidence(self):
        self.put('a.md','timeout 30'); self.put('source.py','TIMEOUT=30'); evidence={'claims':[{'document':'a.md','source':'source.py','claim':'timeout 30','evidence':'TIMEOUT=30'}]}
        self.assertEqual(check(self.root,evidence=evidence)['status'],'pass'); self.put('source.py','TIMEOUT=40'); self.assertEqual(check(self.root,evidence=evidence)['errors'],1)
    def test_drift(self):
        self.put('a.md','a'); self.put('b.md','b'); a=snapshot(LocalConnector(self.root)); self.put('a.md','changed'); (self.root/'b.md').unlink(); self.put('c.md','c'); b=snapshot(LocalConnector(self.root)); self.assertEqual(drift(a,b),{'added':['c.md'],'removed':['b.md'],'changed':['a.md']})
    def test_retrieval(self):
        self.put('a.md','bearer token authentication'); self.put('b.md','timeout duration'); r=retrieval_eval(LocalConnector(self.root),[{'query':'bearer token','relevant':['a.md']}],1); self.assertEqual(r['recall_at_k'],1); self.assertEqual(r['mrr_at_k'],1)
    def test_retrieval_miss(self):
        self.put('a.md','bearer'); r=retrieval_eval(LocalConnector(self.root),[{'query':'banana','relevant':['a.md']}],1); self.assertEqual(r['recall_at_k'],0)
    def test_no_checks(self):
        self.assertEqual(check(self.root)['status'],'no_checks')
    def test_symlink(self):
        self.put('a.md','text')
        try: (self.root/'alias.md').symlink_to(self.root/'a.md')
        except OSError: self.skipTest('symlinks unavailable')
        self.assertEqual(len(list(LocalConnector(self.root).documents())),1)
    def test_duplicate_anchor(self):
        self.put('a.md','# Intro\n# Intro\n[x](#intro-1)'); self.assertEqual(check(self.root)['status'],'pass')
    def test_cli_exit(self):
        self.put('a.md','[x](missing.md)'); out=StringIO()
        with redirect_stdout(out): self.assertEqual(main(['check',str(self.root)]),1)
        self.assertEqual(json.loads(out.getvalue())['errors'],1)
    def test_cli_invalid_root(self):
        with redirect_stderr(StringIO()): self.assertEqual(main(['check',str(self.root/'missing')]),2)
    def test_unicode(self):
        self.put('a.md','# 日本語\n[x](#日本語)'); self.assertEqual(check(self.root)['status'],'pass')
    def test_skip_hidden(self):
        self.put('.git/x.md','bad'); self.put('a.md','ok'); self.assertEqual(len(list(LocalConnector(self.root).documents())),1)

if __name__=='__main__': unittest.main()
