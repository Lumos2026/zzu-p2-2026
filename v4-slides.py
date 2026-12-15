"""Template-aware generation, in-place edits to a copy, and page audit."""
from case import *
import deckqa
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.text import MSO_AUTO_SIZE
def box(q):
    return [round((x or 0)/12700,1) for x in (q.left,q.top,q.width,q.height)]
def shape(q):
    v=dict(id=q.shape_id,name=q.name,box=box(q),kind=str(q.shape_type),text=getattr(q,'text',''))
    if hasattr(q,'image'):v['image_sha256']=hashlib.sha256(q.image.blob).hexdigest()
    if q.is_placeholder:v.update(slot=q.placeholder_format.idx,role=str(q.placeholder_format.type))
    if q.has_table:v['table']=[[c.text for c in row.cells] for row in q.table.rows]
    if q.has_chart:v['chart']=[(s.name,list(s.values)) for s in q.chart.series]
    if hasattr(q,'shapes'):v['children']=[shape(z) for z in q.shapes]
    return v
def inspect(path):
    d=Presentation(path);w,h=d.slide_width/12700,d.slide_height/12700
    out=dict(size_pt=[w,h],sha256=digest(path),slides=[],layouts=[],warnings=[])
    for m,master in enumerate(d.slide_masters):
        for j,l in enumerate(master.slide_layouts):
            out['layouts'].append(dict(master=m,index=j,name=l.name,part=str(l.part.partname),slots=[shape(q) for q in l.placeholders]))
    for i,s in enumerate(d.slides,1):
        ns=s.notes_slide.notes_text_frame if s.has_notes_slide else None
        r=dict(page=i,layout=str(s.slide_layout.part.partname),master=str(s.slide_layout.slide_master.part.partname),notes=ns.text if ns else '',shapes=[shape(q) for q in s.shapes])
        out['slides'].append(r)
        for v in r['shapes']:
            x,y,a,b=v['box']
            if v['text'] and (min(x,y)<-1 or x+a>w+1 or y+b>h+1):out['warnings'].append(f"{i}:{v['id']} outside slide")
        if not r['notes'].strip():out['warnings'].append(f'{i} missing notes')
    return out
def fill(q,text,pt=None):
    if not q.has_text_frame:raise ValueError('target is not text')
    t=q.text_frame
    t.clear();t.word_wrap=True
    for i,line in enumerate(text if isinstance(text,list) else [text]):
        p=t.add_paragraph() if i else t.paragraphs[0]
        p.text=str(line)
        if pt is not None:p.font.size=Pt(pt)
    if pt:t.auto_size=MSO_AUTO_SIZE.NONE
def make(plan,path):
    src=plan.get('start') or plan.get('template')
    if src and Path(src).resolve()==path.resolve():raise ValueError('protect source')
    d=Presentation(src) if src else Presentation()
    if plan.get('start') and plan.get('template'):raise ValueError('choose start or template')
    if plan.get('migration') and Path(plan['migration']['file']).resolve()==path.resolve():raise ValueError('protect input')
    cross=deckqa.transfer(plan['migration'],plan) if plan.get('migration') else None
    pages=plan['slides']; old=list(d.slides)
    if plan.get('count',len(pages))!=len(pages):raise ValueError('slide count')
    if plan.get('seconds') and sum(p['sec'] for p in pages)>plan['seconds']:raise ValueError('timing exceeds budget')
    if plan.get('start'):
        if len(pages)!=len(old):raise ValueError('edit plan needs one entry per original slide')
    else:
        for sid in list(d.slides._sldIdLst):
            d.part.drop_rel(sid.rId);d.slides._sldIdLst.remove(sid)
    records=[];issues=[]
    for i,p in enumerate(pages,1):
        if plan.get('start'):s=old[i-1]
        else:s=d.slides.add_slide(d.slide_masters[p.get('master',0)].slide_layouts[p['layout']])
        def find(key):
            if key.startswith('id:'):return next(q for q in s.shapes if q.shape_id==int(key[3:]))
            return s.placeholders[int(key)]
        for key,val in p.get('slots',{}).items():fill(find(key),val,p.get('pt',{}).get(key))
        for op in p.get('replace',[]):
            q=find(op['key'])
            deckqa.replace_runs(q.text_frame,op['old'],op['new'])
        for op in p.get('cells',[]):
            q=find(op['key']).table.cell(*op['rc'])
            deckqa.replace_runs(q.text_frame,op['old'],op['new'])
        for op in p.get('update_chart',[]):
            find(op['key']).chart.replace_data(deckqa.series_data(op))
        for t in p.get('add',[]):
            x,y,w,h=map(Pt,t['box'])
            if 'chart' in t:q=deckqa.add_chart(s,t['chart'],x,y,w,h)
            elif 'image' in t:
                from PIL import Image
                with Image.open(t['image']) as im:a,b=im.size
                scale=min(w/a,h/b)
                q=s.shapes.add_picture(t['image'],int(x+(w-scale*a)/2),int(y+(h-scale*b)/2),int(scale*a),int(scale*b))
            elif 'table' in t:
                rows=t['table'];q=s.shapes.add_table(len(rows),len(rows[0]),x,y,w,h)
                for ri,row in enumerate(rows):
                    for ci,val in enumerate(row):
                        cell=q.table.cell(ri,ci);cell.text=str(val)
                        cell.text_frame.paragraphs[0].font.size=Pt(t.get('pt',16))
            else:
                q=s.shapes.add_textbox(x,y,w,h);fill(q,t['text'],t.get('pt',18))
            q.name=t['name']
        if p.get('notes'):
            ns=s.notes_slide.notes_text_frame
            if ns is None:issues.append(f'{i} unavailable notes placeholder')
            else:ns.text=p['notes']+'\n'+'\n'.join(p.get('refs',[]))
        if not p.get('refs'):issues.append(f'{i} missing source')
        records.append(dict(page=i,**p))
    path.parent.mkdir(parents=True,exist_ok=True)
    d.save(path)
    after=inspect(path)
    if src:
        before=inspect(src)
        after['source_sha256']=before['sha256']
        if plan.get('start'):
            for a,b in zip(before['slides'],after['slides']):
                x={v['id']:v for v in a['shapes']};y={v['id']:v for v in b['shapes']}
                b['changed_ids']=[k for k in sorted(set(x)|set(y)) if x.get(k)!=y.get(k)]
                b['notes_changed']=a['notes']!=b['notes']
    if cross:after['migration']=cross
    try:after['links']=deckqa.actual_chain(path)
    except Exception as e:issues.append('check inheritance: '+str(e))
    if plan.get('seconds'):after['timing']=deckqa.rehearsal(plan)
    after['warnings']+=issues
    after['plan']=records
    save(path.with_suffix('.pages.json'),after)
    print(len(after['slides']),after['warnings'])
def render(path):
    import tempfile
    binary=shutil.which('soffice') or shutil.which('libreoffice')
    if not binary:raise ValueError('office renderer unavailable')
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([binary,'-env:UserInstallation='+Path(t).resolve().as_uri(),'--headless','--convert-to','pdf','--outdir',str(path.parent),str(path)],check=True,timeout=100)
    pdf=path.with_suffix('.pdf')
    if not pdf.exists() or pdf.stat().st_mtime<path.stat().st_mtime:raise ValueError('missing or stale PDF')
    if shutil.which('pdftoppm'):subprocess.run(['pdftoppm','-png','-scale-to','1440',str(pdf),str(path.with_suffix(''))],timeout=75,check=True)
if __name__=='__main__':
    op=sys.argv[1];p=Path(sys.argv[2])
    if op=='inspect':save(sys.argv[3],inspect(p))
    elif op=='build':make(read(p),Path(sys.argv[3]))
    elif op=='render':render(p.resolve())
    else:raise ValueError(op)

