"""Compile a graph with typed links, compartments, interface constraints and a keyed legend."""
from ink import *
import collections
def render(spec):
    s=copy.deepcopy(spec);nodes={n['id']:n for n in s['nodes']}
    if len(nodes)!=len(s['nodes']):raise ValueError('duplicate node')
    W,H=s['size'];issues=[];adj=collections.defaultdict(list);used=set()
    regions={r['id']:r for r in s.get('regions',[])}
    for n in nodes.values():
        if n.get('region'):
            a,b,w,h=regions[n['region']]['rect'];x,y,u,v=n['box']
            if not (a+u/2<=x<=a+w-u/2 and b+v/2<=y<=b+h-v/2):issues.append(n['id']+' crosses assigned region')
    for e in s['edges']:
        u,v=e['from'],e['to'];a,b=nodes[u],nodes[v];adj[u].append(v)
        if e.get('kind'):
            t=s['types'][e['kind']];used.add(e['kind'])
            for key in ['end','color','dash']:
                if key in t:
                    if key in e and e[key]!=t[key]:raise ValueError(e['id']+' sign or style conflict')
                    e[key]=t[key]
        if e.get('kind')=='inhibit' and e['end']!='bar':raise ValueError('inhibition must use T')
        if e.get('kind')=='bind' and e['end']!='line':raise ValueError('binding must be undirected')
        if e.get('kind')=='transport' and (not a.get('entity') or a['entity']!=b.get('entity') or a.get('region')==b.get('region')):
            issues.append(e['id']+' verify transport state or compartment')
        if 'ports' in e:
            if len(e['ports'])!=2:raise ValueError('two ports required')
            for n,port,role in zip([a,b],e['ports'],['out','in']):
                if n.get('ports',{}).get(port)!=[role,e['kind']]:raise ValueError(e['id']+' interface '+port)
        if e.get('return_y') is not None:
            y=e['return_y']
            if y<10 or y>H-10:raise ValueError('return outside canvas')
            e['via']=[[a['box'][0],y],[b['box'][0],y]]
        if 'label' in e and 'at' not in e:
            e['at']=[(a['box'][0]+b['box'][0])/2,e.get('return_y',(a['box'][1]+b['box'][1])/2)-12]
    for start,end in s.get('must_reach',[]):
        seen=set();queue=[start]
        while queue:
            q=queue.pop()
            if q not in seen:seen.add(q);queue.extend(adj[q])
        if end not in seen:issues.append('no route '+start+' -> '+end)
    for k in s.get('bom',[]):
        if k not in nodes:issues.append('missing component '+k)
    r,ledger,warnings=scene(s)
    def group(k):return next(q for q in r.iter() if q.get('id')==k)
    for reg in regions.values():
        if reg.get('membrane'):
            x,y,w,h=reg['rect']
            for v in [y+2,y+h-2]:stroke(group(reg['id']),x,v,x+w,v,'#9599aa',2)
    for n in nodes.values():
        g=group(n['id']);x,y,w,h=n['box'];rect=g[0]
        if n.get('shape')=='capsule':rect.set('rx',str(h/2))
        if n.get('shape')=='instrument':
            for i in range(3):stroke(g,x-w/2+9+i*6,y-h/2+7,x-w/2+9+i*6,y-h/2+13,'#31586e',2)
        if n.get('shape')=='decision':
            g.remove(rect)
            q=add(g,'polygon',points=f'{x-w/2},{y} {x},{y-h/2} {x+w/2},{y} {x},{y+h/2}',fill=rect.get('fill'),stroke=rect.get('stroke'),stroke_width=2)
            g.remove(q);g.insert(0,q)
            if len(adj[n['id']])<2:issues.append('decision lacks alternatives '+n['id'])
    if used:
        key=add(r,'g',id='relation-legend');x,y=s.get('legend_at',[28,H-28]);first=x
        for name,t in s['types'].items():
            if name not in used:continue
            width=72+sum(17 if ord(c)>255 else 10 for c in t['label'])
            if x+width>W:x=first;y+=30
            if y+10>H:issues.append('legend overflow')
            link(key,[(x,y),(x+38,y)],t['end'],t.get('color','#236889'),t.get('dash'))
            label(key,x+50,y+5,t['label'],16,'start');x+=width
            ledger.append(dict(kind=name,style=t,edge_ids=[e['id'] for e in s['edges'] if e.get('kind')==name]))
    return r,ledger,issues+warnings
def compare(base,edited,allow):
    def index(path):
        out={}
        def walk(n,key):
            here=n.get('id') or key
            if here in out:raise ValueError('duplicate '+here)
            out[here]=(n.tag,dict(n.attrib),n.text,n.tail,[c.get('id',c.tag) for c in n])
            for i,c in enumerate(n):walk(c,here+'/'+str(i))
        walk(E.parse(path).getroot(),'root')
        return out
    before=index(base);after=index(edited)
    delta={k:dict(before=before.get(k),after=after.get(k)) for k in sorted(before.keys()|after.keys()) if before.get(k)!=after.get(k)}
    return dict(base=digest(base),edited=digest(edited),changes=delta,unexpected=sorted(set(delta)-set(allow)),unchanged_requests=sorted(set(allow)-set(delta)))
if __name__=='__main__':
    if sys.argv[1]=='draw':write(*render(read(sys.argv[2])),sys.argv[3])
    elif sys.argv[1]=='diff':
        d=compare(sys.argv[2],sys.argv[3],sys.argv[5:]);save(sys.argv[4],d)
        print('extra',d['unexpected'],'not changed',d['unchanged_requests'])
        sys.exit(int(bool(d['unexpected'] or d['unchanged_requests'])))

