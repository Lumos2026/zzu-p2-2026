"""Source-driven grouped bars or dots. No aggregation or imputation."""
from ink import *
import csv
def chart(s):
    path=Path(s['csv'])
    with path.open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.DictReader(f,delimiter=s.get('delimiter',',')))
    group=s['x']; cols=s['series']; keys=[x['column'] for x in cols]
    if not rows or not keys or len(set(keys))!=len(keys):raise ValueError('empty or duplicate series')
    if len({r[group] for r in rows})!=len(rows):raise ValueError('duplicate category, resolve grouping first')
    vals=[]; records=[];warnings=[]
    for i,row in enumerate(rows):
        for j,col in enumerate(cols):
            v=float(row[col['column']])
            e=float(row[col['error']]) if col.get('error') else 0
            if not math.isfinite(v+e) or e<0:raise ValueError('invalid row '+str(i+2))
            vals.extend([v-e,v+e])
            records.append(dict(id=f'm{i}-{j}',row=i+2,column=col['column'],category=row[group],raw=row[col['column']],value=v,error=e,error_column=col.get('error'),series=j))
    lo=min(0,min(vals));hi=max(0,max(vals))
    d=(hi-lo or 1)/5;q=10**math.floor(math.log10(d))
    step=next(x*q for x in (1,2,2.5,5,10) if x*q>=d)
    a,b=math.floor(lo/step),math.ceil(hi/step)
    if a==b:b+=1
    W=max(940,180+len(rows)*max(110,len(cols)*40),220*len(cols)+100)
    r=paper(W,610,s['mm'],s.get('font','DejaVu Sans'))
    X=136;right=W-44;gap=(right-X)/len(rows)
    def y(v):return 492-362*(v/step-a)/(b-a)
    label(r,32,35,s['title'],24,'start',weight=700)
    label(r,30,315,s['y'],18).set('transform','rotate(-90 30 315)')
    for i in range(a,b+1):
        Y=y(i*step)
        stroke(r,X,Y,right,Y,'#758b99' if i==0 else '#e2e9ec',1.5)
        label(r,X-14,Y+6,format(i*step,'.10g'),16,'end')
    for j,col in enumerate(cols):
        x=X+j*(right-X)/len(cols)
        add(r,'rect',x=x,y=67,width=15,height=15,fill=col['color'])
        label(r,x+25,81,col['label'],17,'start')
    for i,row in enumerate(rows):
        label(r,X+(i+.5)*gap,522,row[group],16)
        if len(row[group])*10>gap:warnings.append('long category '+row[group])
    label(r,(X+right)/2,562,s.get('xlabel',group),18)
    label(r,X,595,s.get('note',''),15,'start')
    if any(c.get('error') for c in cols) and not s.get('note'):warnings.append('define uncertainty')
    if s.get('mode','bar') not in ['bar','dot']:raise ValueError('use bar or dot')
    source_hash=digest(path)
    for m in records:
        j=m['series']; col=cols[j];unit=.76*gap/len(cols)
        x=X+(m['row']-2+.12)*gap+unit*(j+.5)
        v=m['value'];e=m['error'];Y=y(v)
        g=add(r,'g',id=m['id'],data_row=m['row'],data_column=m['column'],data_value=m['raw'])
        if s.get('mode')=='dot':add(g,'circle',cx=x,cy=Y,r=6,fill=col['color'])
        else:add(g,'rect',x=x-unit*.40,y=min(Y,y(0)),width=unit*.8,height=abs(Y-y(0)),fill=col['color'])
        if e:
            stroke(g,x,y(v-e),x,y(v+e))
            for z in (v-e,v+e):stroke(g,x-6,y(z),x+6,y(z))
        if s.get('values'):label(g,x,y(v+e)-10,m['raw'],15)
        m.update(x=x,y=Y,color=col['color'],input_sha256=source_hash)
        assert math.isclose(((492-Y)/362*(b-a)+a)*step,v,abs_tol=1e-10)
    return r,records,warnings
if __name__=='__main__':write(*chart(read(sys.argv[1])),sys.argv[2])

