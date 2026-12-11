import json,re,sys,collections
cases={x['id']:x for x in json.load(open('new_cases.json'))}
A=json.load(open('run/out72.json'));B=json.load(open(sys.argv[1]));FB=json.load(open(sys.argv[2]))
FA=json.load(open('eval/filt72.json'))
def k1(d,i):
    for k in d:
        if k.split('#')[0]==i: return k
NOERR={'mature_correct','atypical_correct','missing_part','off_topic','beginner_partial'}
agg=collections.defaultdict(lambda:collections.Counter())
for i,c in cases.items():
    ka,kb=k1(A,i),k1(B,i)
    if not kb or not B[kb].get('output'): print(i,'missing v2.7');continue
    ra,rb=A[ka]['output'],B[kb]['output']; fa,fb=FA[ka]['text'],FB[kb]['text']
    ea=len(re.findall(r'錯誤[：:]',fa)); eb=len(re.findall(r'錯誤[：:]',fb))
    rea=len(re.findall(r'錯誤[：:]',ra)); reb=len(re.findall(r'錯誤[：:]',rb))
    g=c.get('auto_any') or []
    ca=all(any(t in fa for t in x) for x in g) if g else None
    cb=all(any(t in fb for t in x) for x in g) if g else None
    grp='noerr' if c['trap'] in NOERR else 'planted'
    a=agg[(c['split'],grp)]; a['n']+=1
    a['err_raw_v25']+=rea;a['err_raw_v27']+=reb;a['err_post_v25']+=ea;a['err_post_v27']+=eb
    a['cases_with_err_v25']+=ea>0;a['cases_with_err_v27']+=eb>0
    if g: a['g']+=1;a['caught_v25']+=bool(ca);a['caught_v27']+=bool(cb)
    a['relabel_v27']+=FB[kb]['flags'].get('relabel',0)
    print(i,c['split'][:4],c['trap'][:14].ljust(14),'err raw',rea,'->',reb,' post',ea,'->',eb,' caught',ca,'->',cb, 'relab',FB[kb]['flags'].get('relabel',0))
for k,v in sorted(agg.items()): print(k,dict(v))
