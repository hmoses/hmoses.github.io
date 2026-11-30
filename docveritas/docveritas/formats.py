"""Bounded, local-only extraction for structured documentation formats."""
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile, BadZipFile
from defusedxml import ElementTree as ET
from pypdf import PdfReader

STRUCTURED = {'.pdf', '.docx', '.xml', '.dita', '.ditamap'}
XML_TYPES = {'.xml', '.dita', '.ditamap'}
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
MAX_EXPANDED = 20_000_000
MAX_PAGES = 300
MAX_TEXT = 4_000_000

@dataclass
class Extracted:
    text: str = ''
    anchors: set[str] = field(default_factory=set)
    links: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    anchor_check: bool = False
    skipped: int = 0

def xml_tree(data):
    # Permit DITA's ordinary DOCTYPE declaration, but never resolve entities or DTDs.
    return ET.fromstring(data, forbid_dtd=False, forbid_entities=True, forbid_external=True)

def local(tag):
    return tag.rsplit('}', 1)[-1]

def xml_extract(data, ext):
    out = Extracted(anchor_check=True)
    root = xml_tree(data)
    if ext == '.ditamap' and local(root.tag) not in {'map','bookmap'}:
        out.warnings.append('Nonstandard DITA map root; specialization/schema not validated')
    dita = ext in {'.dita','.ditamap'}
    def walk(el, topic=None):
        tag = local(el.tag)
        ident = el.get('id') or el.get('{http://www.w3.org/XML/1998/namespace}id')
        if dita and (tag in {'topic','concept','task','reference','glossentry','troubleshooting'} or ' topic/topic ' in (el.get('class') or '')):
            topic = ident or topic
        if ident:
            scoped = f'{topic}/{ident}' if dita and topic and topic != ident else ident
            if scoped in out.anchors: out.errors.append(f'Duplicate ID: {scoped}')
            out.anchors.add(scoped)
            if not dita or not topic or ident == topic: out.anchors.add(ident)
        for attr in ('href','conref','conrefend') if dita else ('href','{http://www.w3.org/1999/xlink}href'):
            value = el.get(attr)
            if not value: continue
            if el.get('scope') in {'external','peer'} or el.get('format') == 'html' and value.startswith('http'):
                out.skipped += 1
            elif dita and value.startswith('#./') and topic:
                out.links.append('#'+topic+'/'+value[3:])
            else: out.links.append(value)
        for attr in ('keyref','conkeyref'):
            if el.get(attr): out.skipped += 1
        for child in el: walk(child,topic)
    walk(root)
    out.text = '\n'.join(t.strip() for t in root.itertext() if t.strip())
    return out

def docx_extract(data):
    out=Extracted(anchor_check=True)
    with ZipFile(BytesIO(data)) as z:
        entries=z.infolist()
        if len(entries)>2000 or sum(e.file_size for e in entries)>MAX_EXPANDED:
            raise ValueError('DOCX expansion limit exceeded')
        names=[e.filename for e in entries]
        if len(set(names))!=len(names): raise ValueError('Duplicate ZIP members')
        if any(PurePosixPath(n).is_absolute() or '..' in PurePosixPath(n).parts for n in names): raise ValueError('Unsafe ZIP member')
        if '[Content_Types].xml' not in names or 'word/document.xml' not in names:
            raise ValueError('Missing required DOCX parts')
        xml_tree(z.read('[Content_Types].xml'))
        root=xml_tree(z.read('word/document.xml'))
        if root.tag != W+'document': raise ValueError('Invalid Word document root')
        rels={}
        if 'word/_rels/document.xml.rels' in names:
            for rel in xml_tree(z.read('word/_rels/document.xml.rels')):
                if rel.get('Id'): rels[rel.get('Id')]=rel
        for el in root.iter(W+'bookmarkStart'):
            if el.get(W+'name'): out.anchors.add(el.get(W+'name'))
        for el in root.iter(W+'hyperlink'):
            if el.get(W+'anchor'): out.links.append('#'+el.get(W+'anchor'))
            rid=el.get(R+'id')
            if rid:
                if rid not in rels: out.errors.append('Missing hyperlink relationship: '+rid)
                else: out.skipped+=1 # External/package relationships are not filesystem URLs.
        for rel in rels.values():
            if rel.get('TargetMode')=='External': continue
            target=rel.get('Target','')
            import posixpath
            normalized=posixpath.normpath(target.lstrip('/') if target.startswith('/') else 'word/'+target)
            if normalized not in names: out.errors.append('Missing package relationship target: '+target)
        out.text='\n'.join(''.join(t.text or '' for t in p.iter(W+'t')) for p in root.iter(W+'p'))
    if not out.text.strip(): out.warnings.append('No extractable body text')
    return out

def pdf_extract(data):
    out=Extracted()
    reader=PdfReader(BytesIO(data),strict=True)
    if reader.is_encrypted: raise ValueError('Encrypted PDF not supported')
    if len(reader.pages)>MAX_PAGES: raise ValueError('PDF page limit exceeded')
    texts=[]; total=0
    for i,page in enumerate(reader.pages,1):
        t=page.extract_text() or ''
        total+=len(t)
        if total>MAX_TEXT: raise ValueError('PDF extracted text limit exceeded')
        if not t.strip(): out.warnings.append(f'Page {i}: no extractable text; OCR not performed')
        texts.append(t)
    if not texts: out.warnings.append('PDF contains no pages')
    out.text='\n'.join(texts)
    return out

def extract(data,ext):
    try:
        out=pdf_extract(data) if ext=='.pdf' else docx_extract(data) if ext=='.docx' else xml_extract(data,ext)
        if len(out.text)>MAX_TEXT: raise ValueError('Extracted text limit exceeded')
        return out
    except Exception as exc:
        # Never silently omit malformed documents. Report exception type only to avoid leaking content.
        return Extracted(errors=[f'Unable to parse {ext}: {type(exc).__name__}'])
