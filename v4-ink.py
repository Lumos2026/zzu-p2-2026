"""SVG primitives. Coordinates in viewBox units, IDs anchor the edit ledger."""
import sys,math,shutil,subprocess,copy,unicodedata
from pathlib import Path
from xml.etree import ElementTree as E
from case import save,read,digest
NS='http://www.w3.org/2000/svg'
E.register_namespace('',NS)
E.register_namespace('xlink','http://www.w3.org/1999/xlink')
def add(p,tag,**kw):
    return E.SubElement(p,'{'+NS+'}'+tag,{k.replace('_','-'):str(v) for k,v in kw.items() if v is not None})
def label(p,x,y,text,size=19,anchor='middle',fill='#152f42',weight=400):
    a=add(p,'text',x=x,y=y,font_size=size,font_weight=weight,text_anchor=anchor,fill=fill)
    a.text=str(text)
    return a
def stroke(g,x,y,X,Y,c='#385366',w=2,dash=None):
    return add(g,'line',x1=x,y1=y,x2=X,y2=Y,stroke=c,stroke_width=w,stroke_dasharray=dash)
def link(g,points,kind='arrow',c='#236889',dash=None):
    for a,b in zip(points,points[1:]):
        if not dash:
            stroke(g,*a,*b,c,2.5);continue
        import re
        pattern=list(map(float,re.split('[, ]+',dash.strip())))
        if not pattern or min(pattern)<.2:raise ValueError('dash pattern')
        dx=b[0]-a[0];dy=b[1]-a[1];length=math.hypot(dx,dy)
        pos=0;idx=0
        while pos<length:
            stop=min(length,pos+pattern[idx%len(pattern)])
            if not idx%2:stroke(g,a[0]+dx*pos/length,a[1]+dy*pos/length,a[0]+dx*stop/length,a[1]+dy*stop/length,c,2.5)
            pos=stop;idx+=1
    if kind=='line':return
    if kind not in ('bar','arrow'):raise ValueError(kind)
    (u,v),(x,y)=points[-2:]
    t=math.atan2(y-v,x-u)
    dx,dy=math.cos(t),math.sin(t)
    if math.hypot(x-u,y-v)<13:raise ValueError('short end segment')
    if kind=='bar':stroke(g,x-9*dy,y+9*dx,x+9*dy,y-9*dx,c,4)
    else:add(g,'polygon',points=f'{x},{y} {x-13*dx-6*dy},{y-13*dy+6*dx} {x-13*dx+6*dy},{y-13*dy-6*dx}',fill=c)
def paper(w,h,mm,font='DejaVu Sans'):
    root=E.Element('{'+NS+'}svg',dict(width=f'{mm}mm',height=f'{mm*h/w:.5f}mm',viewBox=f'0 0 {w} {h}'))
    root.set('font-family',font)
    add(root,'rect',width=w,height=h,fill='white')
    return root
def box_exit(b,target):
    x,y,w,h=b
    u,v=target
    dx,dy=u-x,v-y
    scale=max(abs(dx)*2/w,abs(dy)*2/h)
    if scale<=1:raise ValueError('route waypoint inside node')
    return x+dx/scale,y+dy/scale
def scene(s):
    W,H=s['size']
    root=paper(W,H,s['mm'],s.get('font','DejaVu Sans'))
    ledger=[];warnings=[];boxes={}
    def layer(key):return add(root,'g',id='layer-'+key)
    def record(parent,n):
        if not n['ref']:raise ValueError(n['id']+' needs locator')
        ledger.append(n)
        return add(parent,'g',id=n['id'],data_ref=n['ref'])
    bands=layer('regions')
    for n in s.get('regions',[]):
        x,y,w,h=n['rect'];g=record(bands,n)
        add(g,'rect',x=x,y=y,width=w,height=h,fill=n.get('fill','#eef4f7'),rx=8)
        label(g,x+14,y+26,n['label'],17,'start')
    wires=layer('edges');nodes=layer('entities')
    for n in s['nodes']:
        k=n['id'];x,y,w,h=boxes[k]=n['box'];g=record(nodes,n)
        if x<w/2 or x+w/2>W or y<h/2 or y+h/2>H:warnings.append('outside '+k)
        for j,(u,v,a,b) in boxes.items():
            if j!=k and abs(x-u)<(w+a)/2 and abs(y-v)<(h+b)/2:warnings.append('overlap '+j+' '+k)
        add(g,'rect',x=x-w/2,y=y-h/2,width=w,height=h,rx=n.get('radius',8),fill=n.get('fill','#e2f1ef'),stroke=n.get('stroke','#16776e'),stroke_width=2)
        lines=n['label'].split('\n');fs=n.get('fs',20)
        for i,line in enumerate(lines):
            label(g,x,y+fs*(.34+1.18*(i-(len(lines)-1)/2)),line,fs,fill=n.get('ink','#102c3a'),weight=600)
            if fs*sum(1 if unicodedata.east_asian_width(ch) in 'WF' else .60 for ch in line)>w-12:warnings.append('text width '+k)
        if len(lines)*fs*1.18>h-4:warnings.append('text height '+k)
    for n in s.get('edges',[]):
        a,b=boxes[n['from']],boxes[n['to']]
        via=n.get('via',[])
        pts=[box_exit(a,via[0] if via else b[:2]),*via,box_exit(b,via[-1] if via else a[:2])]
        if n['end']=='bar':
            (u,v),(x,y)=pts[-2:];d=math.hypot(x-u,y-v)
            if d<20:raise ValueError('increase inhibition clearance')
            pts[-1]=(x-7*(x-u)/d,y-7*(y-v)/d)
        n=dict(n,route=pts)
        g=record(wires,n)
        link(g,pts,n['end'],n.get('color','#236889'),n.get('dash'))
        for j,(x,y,w,h) in boxes.items():
            if j in [n['from'],n['to']]:continue
            for (u,v),(U,V) in zip(pts,pts[1:]):
                if any(abs(u+(U-u)*i/100-x)<w/2 and abs(v+(V-v)*i/100-y)<h/2 for i in range(101)):
                    warnings.append('route '+n['id']+' intersects '+j)
        if n.get('label'):label(g,*n['at'],n['label'],n.get('fs',16))
    captions=layer('annotations')
    for n in s.get('labels',[]):
        label(record(captions,n),*n['at'],n['label'],n.get('fs',18),n.get('anchor','start'),n.get('color','#163952'),n.get('weight',400))
    for p in s.get('comparisons',[]):
        x,y,w,h=p['rect'];g=record(captions,p);rows=p['values']
        peak=max(float(b) for a,b in rows)
        if peak<=0 or min(float(b) for a,b in rows)<0:raise ValueError('use positive comparison')
        for i,(a,b) in enumerate(rows):
            mid=y+h*(i+.5)/len(rows)
            label(g,x-10,mid+6,a,16,'end')
            width=w*float(b)/peak
            add(g,'rect',x=x,y=mid-10,width=width,height=20,fill=p.get('color','#12786c'))
            label(g,x+width+8,mid+6,str(b)+' '+p['unit'],16,'start')
    return root,ledger,warnings
def patch(path,edits):
    root=E.parse(path).getroot();changes=[]
    for e in edits:
        matches=[n for n in root.iter() if n.get('id')==e['id']]
        if len(matches)!=1:raise ValueError('ambiguous or missing '+e['id'])
        node=matches[0]
        for key,new in e['set'].items():
            if key=='#text':
                if len(node):raise ValueError('target leaf tspan instead')
                old=node.text;node.text=str(new)
            else:
                if key.startswith('on') or key=='id' or 'href' in key:raise ValueError(key)
                old=node.get(key);node.set(key,str(new))
            changes.append(dict(id=e['id'],field=key,before=old,after=new,ref=e['ref']))
    return root,changes,[]
def write(root,items,issues,out):
    ids=[n.get('id') for n in root.iter() if n.get('id')]
    if len(ids)!=len(set(ids)):raise ValueError('duplicate ids')
    out=Path(out);out.parent.mkdir(exist_ok=True,parents=True)
    E.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
    save(out.with_suffix('.map.json'),dict(svg=digest(out),records=items,warnings=issues))
    print(out,issues)
def export(path,dpi):
    path=Path(path)
    pdf=path.with_suffix('.pdf');png=path.with_suffix('.png')
    errors=[]
    try:
        if shutil.which('inkscape'):
            for dest in [pdf,png]:
                subprocess.run(['inkscape',str(path),'--export-filename='+str(dest),'--export-dpi='+str(dpi)],check=True,timeout=60)
            return 'inkscape'
    except Exception as e:errors.append(str(e))
    try:
        import cairosvg
        cairosvg.svg2pdf(url=str(path),write_to=str(pdf),dpi=96)
        cairosvg.svg2png(url=str(path),write_to=str(png),dpi=96,scale=dpi/96)
        return 'cairosvg'
    except Exception as e:errors.append(str(e))
    try:
        import pymupdf as f
        raw=f.open(str(path))
        doc=f.open(stream=raw.convert_to_pdf(),filetype='pdf')
        # MuPDF SVG unit support varies. Enforce declared physical width.
        import re
        width=E.parse(path).getroot().get('width','')
        m=re.fullmatch(r'([0-9.]+)(mm|cm|in|px|pt)',width)
        if m:
            pt=float(m[1])*dict(mm=72/25.4,cm=72/2.54,**{'in':72},px=.75,pt=1)[m[2]]
            dest=f.open();page=dest.new_page(width=pt,height=pt*doc[0].rect.height/doc[0].rect.width)
            page.show_pdf_page(page.rect,doc,0); doc=dest
        doc.save(str(pdf));doc[0].get_pixmap(dpi=dpi).save(str(png))
        return 'pymupdf'
    except Exception as e:errors.append(str(e))
    raise RuntimeError(errors)
if __name__=='__main__':
    op,src,dst=sys.argv[1:4]
    if op=='draw':write(*scene(read(src)),dst)
    elif op=='patch':
        s=read(src)
        if Path(s['base']).resolve()==Path(dst).resolve():raise ValueError('preserve source')
        write(*patch(s['base'],s['edits']),dst)
    elif op=='export':print(export(src,int(dst)))
    else:raise ValueError(op)

