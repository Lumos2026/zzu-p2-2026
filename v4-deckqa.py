"""Evidence-aware PowerPoint operations. Use via slides.py or standalone."""
import re,sys,math,collections,posixpath,zipfile,hashlib,subprocess,shutil
from pathlib import Path
from xml.etree import ElementTree as ET
from case import read,save,digest
def replace_runs(frame,old,new):
    if not old:raise ValueError('empty target')
    hits=[]
    for p in frame.paragraphs:
        runs=list(p.runs);joined=''.join(r.text for r in runs)
        if joined!=p.text and old in p.text:raise ValueError('field or break in target')
        for match in re.finditer('(?='+re.escape(old)+')',joined):hits.append((runs,match.start()))
    if len(hits)!=1:raise ValueError('missing or ambiguous '+old)
    runs,start=hits[0];end=start+len(old);offset=0
    for run in runs:
        txt=run.text;n=offset+len(txt)
        if n>start and offset<end:
            run.text=txt[:max(0,start-offset)]+(new if offset<=start<n else '')+txt[max(0,end-offset):]
        offset=n
def series_data(s):
    from pptx.chart.data import CategoryChartData
    d=CategoryChartData();d.categories=s['categories']
    if len(set(s['categories']))!=len(s['categories']):raise ValueError('duplicate categories')
    if not s['series'] or not s['categories']:raise ValueError('empty graph')
    for name,vs in s['series'].items():
        if len(vs)!=len(s['categories']) or any(v is not None and not math.isfinite(v) for v in vs):raise ValueError('bad series '+name)
        d.add_series(name,vs,number_format=s.get('format','General'))
    return d
def add_chart(slide,s,x,y,w,h):
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Pt
    t={'bar':XL_CHART_TYPE.BAR_CLUSTERED,'columns':XL_CHART_TYPE.COLUMN_CLUSTERED,'line':XL_CHART_TYPE.LINE_MARKERS}
    frame=slide.shapes.add_chart(t[s['kind']],x,y,w,h,series_data(s))
    c=frame.chart;c.has_legend=len(s['series'])>1
    if c.has_legend:c.legend.include_in_layout=False
    if s.get('unit'):
        c.value_axis.has_title=True;c.value_axis.axis_title.text_frame.text=s['unit']
    for a in (c.category_axis,c.value_axis):a.tick_labels.font.size=Pt(s.get('pt',14))
    return frame
def transfer(spec,plan):
    """Explicit object map, source page numbers are one-based."""
    from pptx import Presentation
    d=Presentation(spec['file']);used=set();cross=[]
    for i,p in enumerate(plan['slides'],1):
        page=p.get('from_page',i);s=d.slides[page-1]
        for slot,oid in p.get('copy_text',{}).items():
            q=next(q for q in s.shapes if q.shape_id==oid)
            if not q.has_text_frame or not q.text:raise ValueError('not a source text object')
            if slot in p.get('slots',{}):raise ValueError('duplicate target '+slot)
            p.setdefault('slots',{})[slot]=[par.text for par in q.text_frame.paragraphs]
            used.add((page,oid));cross.append(dict(source=[page,oid],target=[i,slot]))
        if p.get('copy_notes') and s.has_notes_slide:p['notes']=s.notes_slide.notes_text_frame.text
    rest=[(i,q.shape_id,q.name) for i,s in enumerate(d.slides,1) for q in s.shapes if (i,q.shape_id) not in used and (getattr(q,'text','') or not q.has_text_frame)]
    return dict(sha256=digest(spec['file']),mapped=cross,review_unmapped=rest)
def actual_chain(file):
    import posixpath
    with zipfile.ZipFile(file) as z:
        paths=set(z.namelist())
        def targets(path):
            rel=posixpath.join(posixpath.dirname(path),'_rels',posixpath.basename(path)+'.rels')
            for e in ET.fromstring(z.read(rel)):
                if e.get('TargetMode')=='External':continue
                dest=posixpath.normpath(posixpath.join(posixpath.dirname(path),e.get('Target'))).lstrip('/')
                yield e.get('Id'),e.get('Type').split('/')[-1],dest
        path='ppt/presentation.xml'
        parts={i:p for i,k,p in targets(path) if k=='slide'}
        res=[]
        for n in ET.fromstring(z.read(path)).findall('./{*}sldIdLst/{*}sldId'):
            path=parts[next(v for k,v in n.attrib.items() if k.endswith('}id'))]
            item={'slide':path,'idx':[e.get('idx','0') for e in ET.fromstring(z.read(path)).iterfind('.//{*}ph')]}
            for key in ('slideLayout','slideMaster','theme'):
                nxt=[p for i,k,p in targets(path) if k==key]
                if len(nxt)!=1 or nxt[0] not in paths:raise ValueError('broken '+key+' in '+path)
                path=nxt[0];item[key]=path
            item['theme_sha256']=hashlib.sha256(z.read(path)).hexdigest()
            res.append(item)
        return res
def rehearsal(plan):
    issues=[];records=[];elapsed=0;estimate=0
    speed=plan.get('speed',{'han':230,'words':130})
    for i,p in enumerate(plan['slides'],1):
        text=p.get('notes','')
        n=len(re.findall(r'[\u3400-\u9fff]',text))
        w=len(re.findall(r'[a-zA-Z0-9]+(?:[.-][a-zA-Z0-9]+)*',text))
        exp=math.ceil(60*(n/speed['han']+w/speed['words'])+p.get('pause',0))
        sec=p.get('sec',0)
        if not text or not p.get('refs'):issues.append(f'{i} missing script or source')
        if exp>sec:issues.append(f'{i} exceeds slot by {exp-sec}s')
        if sec and exp<sec*.45:issues.append(f'{i} check pacing or missing explanation')
        if any(not q.get('q') or not q.get('a') or not q.get('ref') for q in p.get('qa',[])):issues.append(f'{i} unsupported Q&A')
        records.append(dict(page=i,start=elapsed,stop=elapsed+sec,estimate=exp,claim=p.get('claim'),handoff=p.get('handoff'),notes=text,refs=p.get('refs'),qa=p.get('qa',[])))
        elapsed+=sec;estimate+=exp
    reserve=plan.get('reserve',0)
    if max(elapsed,estimate)+reserve>plan['seconds']:issues.append('total including reserve over budget')
    return dict(speed=speed,pages=records,planned=elapsed,estimated=estimate,reserve=reserve,remaining=plan['seconds']-estimate-reserve,issues=issues)
def proof(path,pdf):
    from pptx import Presentation
    import unicodedata
    def norm(t):return re.sub(r'\s+','',unicodedata.normalize('NFKC',t)).replace('\u00ad','')
    d=Presentation(path);issues=[];pages=[]
    if shutil.which('pdftotext'):
        pages=subprocess.check_output(['pdftotext','-layout',str(pdf),'-'],text=True).rstrip('\n\f').split('\f')
    else:
        from pypdf import PdfReader
        pages=[p.extract_text() or '' for p in PdfReader(pdf).pages]
    if len(pages)!=len(d.slides):issues.append('page count mismatch')
    raw=subprocess.check_output(['pdftotext','-raw',str(pdf),'-'],text=True).rstrip('\n\f').split('\f') if shutil.which('pdftotext') else pages
    output=[]
    for i,(s,text) in enumerate(zip(d.slides,pages),1):
        missing=[];rects=[];overlaps=[]
        for q in s.shapes:
            words=[p.text for p in q.text_frame.paragraphs] if q.has_text_frame else []
            if q.has_table:words+=[c.text for row in q.table.rows for c in row.cells]
            for v in words:
                if norm(v) and norm(v) not in norm(text) and (i>len(raw) or norm(v) not in norm(raw[i-1])):missing.append((q.shape_id,v))
            if not any(words) and q.is_placeholder and not q.has_chart and not q.has_table and not hasattr(q,'image'):continue
            x,y,w,h=[(v or 0)/12700 for v in (q.left,q.top,q.width,q.height)]
            if w<=0 or h<=0:continue
            for k,a,b,u,v in rects:
                area=max(0,min(x+w,a+u)-max(x,a))*max(0,min(y+h,b+v)-max(y,b))
                if area>0.07*min(w*h,u*v):overlaps.append((k,q.shape_id))
            rects.append((q.shape_id,x,y,w,h))
        if missing:issues.append(f'{i} verify missing text or extraction order')
        if overlaps:issues.append(f'{i} inspect geometry, may be intentional')
        output.append(dict(page=i,missing=missing,possible_overlap=overlaps))
    return dict(deck=digest(path),preview=digest(pdf),pages=output,issues=issues)
def crop(pdf,page,rect,png):
    from PIL import Image
    import tempfile
    if not (0<=rect[0]<rect[2]<=1 and 0<=rect[1]<rect[3]<=1):raise ValueError('normalized crop')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/'page'
        subprocess.run(['pdftoppm','-r','200','-singlefile','-f',str(page),'-l',str(page),'-png',str(pdf),str(tmp)],check=True,timeout=60)
        with Image.open(tmp.with_suffix('.png')) as im:
            box=tuple(round(a*b) for a,b in zip(rect,im.size*2))
            im.crop(box).save(png)
    save(Path(png).with_suffix('.source.json'),dict(source=digest(pdf),page=page,box=box,normalized=rect,output=digest(png)))
if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='crop':crop(args[0],int(args[1]),list(map(float,args[2].split(','))),args[3])
    else:
        if cmd=='time':d=rehearsal(read(args[0]))
        elif cmd=='proof':d=proof(*args[:2])
        elif cmd=='chain':d={'pages':actual_chain(args[0])}
        else:raise ValueError(cmd)
        save(args[-1],d);print(d.get('issues',[]))

