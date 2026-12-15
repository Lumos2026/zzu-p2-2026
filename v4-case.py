"""Read-only inventory and delivery audit. Python 3.10+, local files only."""
import json,sys,hashlib,re,shutil,subprocess,zipfile,struct
from pathlib import Path
from xml.etree import ElementTree as ET
def read(p): return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def save(p,x):
    p=Path(p)
    p.parent.mkdir(exist_ok=True,parents=True)
    tmp=p.with_suffix(p.suffix+'.part')
    tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(p)
def digest(p): return hashlib.file_digest(open(p,'rb'),'sha256').hexdigest() if sys.version_info>=(3,11) else hashlib.sha256(Path(p).read_bytes()).hexdigest()
def inventory(base,work):
    work.mkdir(exist_ok=True,parents=True)
    c=read(base/'case.json')
    files={}
    for i,p in enumerate(sorted(base.rglob('*'))):
        if not p.is_file() or p.is_symlink():continue
        r=files[str(p.relative_to(base))]=dict(bytes=p.stat().st_size,sha256=digest(p))
        try:
            ext=p.suffix.lower()
            if ext=='.pdf':
                dest=work/f'paper-{i}.txt'
                if shutil.which('pdftotext'):
                    subprocess.run(['pdftotext','-layout',str(p),str(dest)],check=True,timeout=40)
                    pages=dest.read_text(errors='replace').rstrip('\f').split('\f')
                else:
                    from pypdf import PdfReader
                    pages=[s.extract_text() or '' for s in PdfReader(p).pages]
                dest.write_text('\n'.join(f'\n[[PDF {j+1}]]\n{a}' for j,a in enumerate(pages)),encoding='utf8')
                r.update(text=str(dest),pages=len(pages),inspect_scans=[j+1 for j,a in enumerate(pages) if len(a.strip())<60])
            if ext=='.docx':
                with zipfile.ZipFile(p) as z:
                    root=ET.fromstring(z.read('word/document.xml'))
                lines=[''.join(x.text or '' for x in n.iterfind('.//{*}t')) for n in root.iterfind('.//{*}p')]
                dest=work/f'word-{i}.txt'
                dest.write_text('\n'.join(f'{j+1} {v}' for j,v in enumerate(lines)),encoding='utf8')
                r.update(text=str(dest))
            if ext in ('.svg','.xml'):
                t=ET.parse(p)
                r['ids']=[n.get('id') for n in t.iter() if n.get('id')]
            if ext in ('.csv','.tsv','.txt','.md'): r['start']=p.read_text(encoding='utf-8-sig')[:450]
            if ext=='.xlsx':
                import openpyxl
                book=openpyxl.load_workbook(p,read_only=True,data_only=True)
                r['sheets']={s.title:[s.max_row,s.max_column] for s in book}
            if ext=='.pptx':
                from slides import inspect
                dest=work/f'deck-{i}.json'
                save(dest,inspect(p))
                r['inventory']=str(dest)
        except Exception as e:r['inspect_manually']=str(e)
    save(work/'index.json',dict(case_id=c.get('case_id'),contract=c.get('output_contract'),files=files))
    print(work/'index.json',list(files))
def required(contract):
    if isinstance(contract,list): return [x if isinstance(x,str) else x.get('name',x.get('key')) for x in contract if isinstance(x,(dict,str))]
    if not isinstance(contract,dict):return []
    for k in ['required','required_fields','fields']:
        if isinstance(contract.get(k),list):return required(contract[k])
    return list(contract.get('properties',contract))
def audit(case,out):
    c=read(case); a=read(out/'result.json')
    issues=[];files={}
    if not c.get('case_id') or a.get('case_id')!=c.get('case_id'):issues.append('case_id')
    contract=c.get('output_contract',{})
    for k in required(contract):
        if k and k not in a:issues.append('missing field '+str(k))
    if isinstance(contract,dict):
        for f in contract.get('files',[]) or []:
            n=f.get('path') if isinstance(f,dict) else f
            if n and not (out/n).is_file():issues.append('missing file '+n)
    for p in sorted(out.rglob('*')):
        if not p.is_file() or p.name=='delivery-check.json':continue
        r=files[str(p.relative_to(out))]=dict(sha256=digest(p),bytes=p.stat().st_size)
        try:
            if not p.stat().st_size:raise ValueError('empty')
            ext=p.suffix.lower()
            if ext=='.json':read(p)
            if ext=='.svg':
                t=ET.parse(p)
                ids=[n.get('id') for n in t.iter() if n.get('id')]
                r.update(ids=len(ids),texts=len(t.findall('.//{*}text')))
                if len(ids)!=len(set(ids)) or not r['texts']:issues.append(p.name+' duplicate ID or no live text')
                for n in t.iter():
                    for v in n.attrib.values():
                        for k in re.findall(r'url\(#([^)]+)\)',v):
                            if k not in ids:issues.append('broken '+k)
            if ext=='.pptx':
                from slides import inspect
                z=inspect(p)
                r['slides']=len(z['slides'])
                r['layouts']=[s['layout'] for s in z['slides']]
                issues.extend(z['warnings'])
            if ext=='.pdf':
                if not p.read_bytes().startswith(b'%PDF-'):raise ValueError('bad PDF')
                if shutil.which('pdfinfo'):
                    meta=subprocess.check_output(['pdfinfo',str(p)],text=True)
                    r['pdf']=[x for x in meta.splitlines() if x.startswith(('Pages:','Page size:'))]
                if shutil.which('pdffonts'): r['fonts']=subprocess.check_output(['pdffonts',str(p)],text=True).splitlines()[2:20]
            if ext=='.png':
                with p.open('rb') as fh:h=fh.read(24)
                if h[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('bad PNG')
                r['pixels']=struct.unpack('>II',h[16:24])
        except Exception as e:issues.append(p.name+' '+str(e))
    save(out/'delivery-check.json',dict(files=files,issues=issues,scope='Structure only. Check scientific meaning and renders separately.'))
    print('issues',issues)
    return int(bool(issues))
if __name__=='__main__':
    op,a,b=sys.argv[1:]
    sys.exit({'scan':inventory,'audit':audit}[op](Path(a),Path(b)))

