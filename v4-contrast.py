"""Build a quantitative single-panel abstract from two exact table rows."""
from ink import *
import csv,decimal
def build(s):
    with open(s['csv'],encoding='utf-8-sig',newline='') as f:
        data=list(csv.DictReader(f,delimiter=s.get('delimiter',',')))
    if len(s['groups'])!=2 or len(set(s['groups']))!=2:raise ValueError('choose exactly two distinct groups')
    chosen=[]
    for k in s['groups']:
        found=[(i,r) for i,r in enumerate(data,2) if r[s['key']]==k]
        if len(found)!=1:raise ValueError('ambiguous or absent group '+k)
        i,row=found[0];v=decimal.Decimal(row[s['metric']])
        if not v.is_finite() or v<0:raise ValueError('use a signed axis for negative outcomes')
        chosen.append((k,i,v))
    a,b=chosen;delta=b[2]-a[2]
    scene=copy.deepcopy(s['scene'])
    for c in scene.get('comparisons',[]):
        if c['id']==s['target']:
            c.update(values=[[k,str(v)] for k,i,v in chosen],unit=s['unit'],ref=f"{s['csv']} records {a[1]}, {b[1]}, column {s['metric']}")
            break
    else:raise ValueError('no comparison anchor')
    for n in scene.get('labels',[]):
        n['label']=n['label'].replace('{delta}',str(delta)).replace('{unit}',s['unit'])
    layers=scene.get('labels',[])+scene.get('nodes',[])+scene.get('comparisons',[])
    covered={n.get('role') for n in layers if n.get('ref')}
    root,ledger,warnings=__import__('ink').scene(scene)
    for missing in sorted({'question','method','result','limit'}-covered):warnings.append('review '+missing)
    ledger.append(dict(source=digest(s['csv']),contrast=b[0]+' minus '+a[0],delta=str(delta),unit=s['unit'],records=[a[1],b[1]]))
    return root,ledger,warnings
if __name__=='__main__':write(*build(read(sys.argv[1])),sys.argv[2])

