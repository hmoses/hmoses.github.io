import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from docveritas.core import LocalConnector, check, snapshot, drift, retrieval_eval
from docveritas.cli import main
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO

class FormatsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.root=Path(temp.name)
    def put(self,name,text):
        p=self.root/name; p.write_text(text,encoding='utf-8'); return p
    def word(self,body,rels=None):
        p=self.root/'guide.docx'
        with ZipFile(p,'w') as z:
            z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>'+body+'</w:body></w:document>')
            if rels: z.writestr('word/_rels/document.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+rels+'</Relationships>')
        return p
    def pdf(self,text=None):
        w=PdfWriter(); p=w.add_blank_page(612,792)
        if text:
            font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
            p[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):w._add_object(font)})})
            stream=DecodedStreamObject(); stream.set_data(f'BT /F1 12 Tf 40 700 Td ({text}) Tj ET'.encode('ascii')); p[NameObject('/Contents')]=w._add_object(stream)
        w.write(self.root/'guide.pdf')
    def test_xml_text_and_anchor(self):
        self.put('a.xml','<guide><title id="setup">Install client</title><link href="#setup"/></guide>'); r=check(self.root); self.assertEqual(r['status'],'pass'); self.assertEqual(r['checks']['anchor'],1); self.assertIn('Install client',next(LocalConnector(self.root).documents()).text)
    def test_bad_xml(self):
        self.put('a.xml','<broken>'); self.assertEqual(check(self.root)['status'],'fail')
    def test_xml_entities_blocked(self):
        self.put('a.xml','<!DOCTYPE x [<!ENTITY leak SYSTEM "file:///etc/passwd">]><x>&leak;</x>'); self.assertEqual(check(self.root)['errors'],1); self.assertEqual(next(LocalConnector(self.root).documents()).text,'')
    def test_duplicate_xml_id(self):
        self.put('a.xml','<r><a id="x"/><b id="x"/></r>'); self.assertEqual(check(self.root)['errors'],1)
    def test_dita_topic_and_map(self):
        self.put('a.dita','<!DOCTYPE topic PUBLIC "-//OASIS//DTD DITA Topic//EN" "topic.dtd"><topic id="intro"><title>Setup</title><body><p id="step">Install</p><xref href="#./step"/></body></topic>'); self.put('a.ditamap','<map><topicref href="a.dita#intro/step"/></map>'); self.assertEqual(check(self.root)['status'],'pass')
    def test_dita_missing_reference(self):
        self.put('a.dita','<topic id="a"><p conref="missing.dita#b/p"/></topic>'); self.assertEqual(check(self.root)['findings'][0]['check'],'local_link')
    def test_dita_keyref_skipped(self):
        self.put('a.dita','<topic id="a"><xref keyref="install"/></topic>'); self.assertEqual(check(self.root)['checks']['references_skipped'],1)
    def test_docx_extraction(self):
        self.word('<w:p><w:bookmarkStart w:name="setup"/><w:r><w:t>Client setup</w:t></w:r><w:hyperlink w:anchor="setup"/></w:p>'); self.assertEqual(check(self.root)['status'],'pass'); self.assertIn('Client setup',next(LocalConnector(self.root).documents()).text)
    def test_docx_missing_bookmark(self):
        self.word('<w:p><w:r><w:t>Client setup</w:t></w:r><w:hyperlink w:anchor="missing"/></w:p>'); self.assertEqual(check(self.root)['findings'][0]['check'],'anchor')
    def test_docx_missing_relationship(self):
        self.word('<w:p><w:r><w:t>Client setup</w:t></w:r><w:hyperlink r:id="rId9"/></w:p>'); self.assertEqual(check(self.root)['errors'],1)
    def test_docx_corrupt(self):
        (self.root/'bad.docx').write_bytes(b'not a zip'); self.assertEqual(check(self.root)['status'],'fail')
    def test_docx_package_reference(self):
        self.word('<w:p><w:r><w:t>Client setup</w:t></w:r></w:p>','<Relationship Id="rId1" Target="media/missing.png"/>'); self.assertEqual(check(self.root)['errors'],1)
    def test_pdf_text_retrieval(self):
        self.pdf('bearer authentication'); self.assertEqual(check(self.root)['status'],'pass'); r=retrieval_eval(LocalConnector(self.root),[{'query':'bearer','relevant':['guide.pdf']}],1); self.assertEqual(r['recall_at_k'],1)
    def test_pdf_blank_incomplete(self):
        self.pdf(); r=check(self.root); self.assertEqual(r['status'],'incomplete'); self.assertEqual(r['findings'][0]['severity'],'warning'); self.assertEqual(r['errors'],0)
    def test_pdf_invalid(self):
        (self.root/'bad.pdf').write_bytes(b'broken'); self.assertEqual(check(self.root)['status'],'fail')
    def test_binary_drift(self):
        self.pdf('first'); a=snapshot(LocalConnector(self.root)); self.pdf('second'); self.assertEqual(drift(a,snapshot(LocalConnector(self.root)))['changed'],['guide.pdf'])
    def test_cross_format_evidence(self):
        self.word('<w:p><w:r><w:t>Timeout 30</w:t></w:r></w:p>'); self.put('source.py','TIMEOUT=30'); r=check(self.root,evidence={'claims':[{'document':'guide.docx','source':'source.py','claim':'Timeout 30','evidence':'TIMEOUT=30'}]}); self.assertEqual(r['status'],'pass')
    def test_cli_incomplete(self):
        self.pdf();
        with redirect_stdout(StringIO()): self.assertEqual(main(['check',str(self.root)]),2)
    def test_retrieval_rejects_malformed(self):
        self.put('bad.xml','<broken>');
        with self.assertRaises(ValueError): retrieval_eval(LocalConnector(self.root),[{'query':'x','relevant':['bad.xml']}],1)
