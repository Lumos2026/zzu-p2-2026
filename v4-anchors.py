"""Check exact source anchors and generate a reversible evidence ledger."""
from case import *
import unicodedata, collections
def norm(s):
    return re.sub(r'\s+', ' ',unicodedata.normalize('NFC',str(s)).replace('\u00ad','')).strip()
def check(index,links):
    issues=[];refs={};records=[];reverse=collections.defaultdict(list)
    base=Path(links.get('base','/input')).resolve()
    cache={}
    for key,s in links['sources'].items():
        fn=s['file'];raw=(base/fn).resolve()
        try:
            if not raw.is_relative_to(base):raise ValueError('outside input')
            meta=index['files'][fn]
            if fn not in cache:
                if digest(raw)!=meta['sha256']:raise ValueError('changed source')
                cache[fn]=Path(meta.get('text',raw)).read_text(encoding='utf-8-sig')
            text=cache[fn]
            if 'page' in s:
                pages=re.split(r'\[\[PDF \d+\]\]\n',text)
                if not 1<=s['page']<len(pages):raise ValueError('page missing')
                text=pages[s['page']]
            if 'lines' in s:
                a,b=s['lines'];lines=text.splitlines()
                if not 1<=a<=b<=len(lines):raise ValueError('line range')
                text='\n'.join(lines[a-1:b])
            q=norm(s['quote'])
            if not q or q not in norm(text):raise ValueError('unmatched quote')
            refs[key]={**s,'sha256':meta['sha256'],'matches':norm(text).count(q)}
        except Exception as e:issues.append([key,str(e)])
    for a in links['claims']:
        k=a['id'];keys=a['refs']
        if not keys or not a.get('claim'):issues.append([k,'unbound claim'])
        for key in keys:
            if key not in refs:issues.append([k,'unverified '+key])
            reverse[key].append(k)
        quotes=' '.join(refs.get(x,{}).get('quote','') for x in keys)
        for literal in a.get('literals',[]):
            if not re.search(r'(?<![\w.+−-])'+re.escape(norm(literal))+r'(?![\w.])',norm(quotes)):
                issues.append([k,'check value and unit '+str(literal)])
        records.append(a)
    ids=[x['id'] for x in records]
    if len(ids)!=len(set(ids)):issues.append(['claims','duplicate id'])
    for key in sorted(set(links.get('required_ids',[]))-set(ids)):issues.append([key,'no supporting claim'])
    return dict(anchors=refs,claims=records,source_to_objects=reverse,issues=issues,
                limit='Literal checks only. Inspect figures, meaning, derivations and scope manually.')
if __name__=='__main__':
    index,links,out=sys.argv[1:]
    data=check(read(index),read(links));save(out,data);print(data['issues']);sys.exit(int(bool(data['issues'])))

