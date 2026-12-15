"""Reconstruct values from the saved SVG and compare to original table records."""
from ink import *
import csv
def verify(spec,path):
    r=E.parse(path).getroot();issues=[];rows=[];ticks=[]
    def near(a,b):return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-9)
    for n in r.findall('{*}text'):
        if n.get('text-anchor')=='end' and n.get('x')=='122':ticks.append((float(n.get('y'))-6,float(n.text)))
    if len(ticks)<2:raise ValueError('need at least two numeric scale anchors from chart.py')
    (y0,v0),(y1,v1)=ticks[0],ticks[-1]
    def value(y):return v0+(y-y0)*(v1-v0)/(y1-y0)
    if not all(near(value(y),v) for y,v in ticks):issues.append('inconsistent scale')
    with open(spec['csv'],encoding='utf-8-sig',newline='') as f:table=list(csv.DictReader(f,delimiter=spec.get('delimiter',',')))
    series=spec['series'];groups=r.findall('{*}g')
    if len(groups)!=len(table)*len(series):issues.append('mark count')
    cats=[n.text for n in r.findall('{*}text') if n.get('y')=='522']
    if cats!=[row[spec['x']] for row in table]:issues.append('category order')
    legends=[n.text for n in r.findall('{*}text') if n.get('y')=='81']
    palette=[n.get('fill') for n in r.findall('{*}rect') if n.get('y')=='67']
    if list(zip(legends,palette))!=[(s['label'],s['color']) for s in series]:issues.append('legend mismatch')
    if len(set(palette))<len(series):issues.append('indistinguishable series colors')
    width=float(r.get('viewBox').split()[2]);gap=(width-180)/len(table)
    for i,row in enumerate(table):
        for j,c in enumerate(series):
            key=f'm{i}-{j}';matches=[g for g in groups if g.get('id')==key]
            if len(matches)!=1:issues.append('missing or duplicate '+key);continue
            g=matches[0];mark=g[0];expected=float(row[c['column']])
            if g.get('transform') or mark.get('transform'):issues.append(key+' unexpected transform')
            if mark.tag.endswith('circle'):actual=value(float(mark.get('cy')));x=float(mark.get('cx'))
            else:
                y=float(mark.get('y'));h=float(mark.get('height'));x=float(mark.get('x'))+float(mark.get('width'))/2
                a,b=value(y),value(y+h)
                if not (near(a,0) or near(b,0)):issues.append(key+' zero baseline')
                actual=a if abs(a)>abs(b) else b
            if not near(x,136+(i+.12)*gap+.76*gap*(j+.5)/len(series)):issues.append(key+' category or series position')
            if not near(actual,expected):issues.append(key+' value')
            if mark.get('fill')!=c['color'] or g.get('data-column')!=c['column']:issues.append(key+' binding')
            err=float(row[c['error']]) if c.get('error') else 0
            bars=g.findall('{*}line')
            if bool(err)!=bool(bars) or (bars and (len(bars)!=3 or not near(value(float(bars[0].get('y1'))),expected-err) or not near(value(float(bars[0].get('y2'))),expected+err))):issues.append(key+' error limits')
            if spec.get('values') and g.findtext('{*}text')!=row[c['column']]:issues.append(key+' text')
            rows.append(dict(id=key,record=i+2,field=c['column'],expected=expected,readback=actual,abs_error=abs(actual-expected)))
    return dict(source=digest(spec['csv']),svg=digest(path),rows=rows,issues=issues,max_error=max((a['abs_error'] for a in rows),default=None))
if __name__=='__main__':
    d=verify(read(sys.argv[1]),sys.argv[2]);save(sys.argv[3],d);print(d['issues']);sys.exit(int(bool(d['issues'])))

