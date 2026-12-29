"""Reconstruct CUDA SM pairs from process-local observations. No driver or GPU needed."""
from collections import defaultdict
from pathlib import Path
import argparse
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'experiments/green-map.json'
MODES=('trace','reverse','plain','pooled')

def require(ok, why):
    if not ok:
        raise ValueError(why)

def indices(words):
    require(type(words) is list and 1 <= len(words) <= 32 and
            all(type(w) is int and 0 <= w <= 0xffffffff for w in words), 'invalid logical mask')
    return {32*k+i for k,w in enumerate(words) for i in range(32) if w & (1<<i)}

def histogram(job):
    entries=job['hist']
    require(isinstance(entries,list) and entries and all(
        isinstance(pair,list) and len(pair)==2 and all(type(v) is int for v in pair)
        and 0<=pair[0]<0xffffffff and pair[1]>0 for pair in entries),'invalid SM histogram')
    data=dict(entries)
    require(len(data)==len(entries) and sum(data.values())==job['threads'],'incomplete histogram')
    return set(data)

def pooled_pairs(pools, sm_count=66):
    """Join solely by shared presence across the six launches, without a singleton map."""
    require(len(pools)==6,'six launches needed')
    sm_codes=defaultdict(int)
    tpc_codes=defaultdict(int)
    for bit,(sms,tpcs) in enumerate(pools):
        for x in sms: sm_codes[x] |= 1<<bit
        for x in tpcs: tpc_codes[x] |= 1<<bit
    require(sm_count in (66,68) and len(sm_codes)==sm_count and
            len(tpc_codes)==len(set(tpc_codes.values()))==sm_count//2,
            'membership coverage or separation failed')
    by_code=defaultdict(set)
    for sm,code in sm_codes.items(): by_code[code].add(sm)
    require(set(by_code)==set(tpc_codes.values()) and all(len(g)==2 for g in by_code.values()),
            'TPC membership does not identify two SMs')
    return {t:by_code[c] for t,c in tpc_codes.items()},dict(tpc_codes)

def analyze_run(mode, rows):
    require(mode in MODES,'unexpected run type')
    dev,res,num,split=rows[:4]
    n=dev['sm']
    require(type(n) is int and n in (66,68),'requires 66 or 68 observed SMs')
    groups=n//2
    require(dev['cc']==89 and res['sm_count']==n and
            res['alignment']==2 and res['min_sm']==2 and num['count']==groups and
            split==dict(split=groups,sm_each=2,alignment_each=2),'unexpected resource geometry')
    rest=rows[4:]
    jobs=[r for r in rest if 'partition' in r]
    acts=[r for r in rest if 'activity' in r]
    stats=[r for r in rest if 'records' in r]
    require(len(jobs)+len(acts)+len(stats)==len(rest),'unexpected record')
    traces={a['activity']:a for a in acts}
    expected=list(range(100,106)) if mode=='pooled' else list(range(groups))
    if mode=='reverse': expected.reverse()
    require([j['partition'] for j in jobs]==[-1,*expected,-2], 'incomplete launch order')
    if mode=='plain':
        require(not acts and not stats and all(j['context']==0 for j in jobs),'untraced control contains activities')
    else:
        ids={j['context'] for j in jobs[1:-1]}
        require(len(acts)==len(traces)==len(expected)==len(ids) and set(traces)==ids and 0 not in ids,
                'ambiguous process-local activity join')
        require(stats==[dict(records=len(acts),dropped=0,errors=0)],'trace incomplete')
    control=histogram(jobs[0])
    require(len(control)==n and control==histogram(jobs[-1]),'full SM control mismatch')
    for j in jobs:
        require(j['threads']==(8192 if 0<=j['partition']<groups else 65536),'unexpected grid')
        require(j['errors']==j['index_errors']==j['migrations']==0,'arithmetic, index or migration discrepancy')
    pairs={}; sm_by_part={}; tpc_by_part={}; pools=[]
    for step,j in enumerate(jobs[1:-1]):
        require(j['seed']==100+step,'seed order')
        sms=histogram(j)
        require(sms<=control,'unexpected SM outside control')
        if mode!='pooled':
            require(len(sms)==2,'singleton spillover or missing SM')
            sm_by_part[j['partition']]=sms
        if mode=='plain': continue
        activity=traces[j['context']]
        tpcs=indices(activity['logical_mask'])
        require(len(sms)==activity['sms']==2*len(tpcs)==2*activity['tpcs'],'size mismatch')
        if mode=='pooled':
            pools.append((sms,tpcs))
        else:
            tpc,=tpcs
            require(tpc not in pairs,'duplicate logical TPC')
            pairs[tpc]=sms
            tpc_by_part[j['partition']]=tpc
    codes={}
    if mode=='pooled':
        pairs,codes=pooled_pairs(pools,n)
        require(set().union(*pairs.values())==control,'incomplete pooled SM coverage')
    else:
        require(set().union(*sm_by_part.values())==control,'isolated sets overlap or miss SMs')
    return dict(sm_by_part=sm_by_part,tpc_by_part=tpc_by_part,pairs=pairs,codes=codes,control=control,
                pool_sizes=[len(sms) for sms,_ in pools],launches=len(jobs),activities=len(acts),
                samples=sum(j['threads'] for j in jobs),selected_samples=sum(j['threads'] for j in jobs[1:-1]))

def summarize(runs):
    require(set(runs)==set(MODES),'missing run')
    require(len({r['driver'] for r in runs.values()})==1,'different drivers')
    results={mode:analyze_run(mode,runs[mode]['observations']) for mode in MODES}
    a,b,c,p=[results[k] for k in MODES]
    require(a['control']==b['control']==c['control']==p['control'],'control sets differ')
    require(a['sm_by_part']==b['sm_by_part']==c['sm_by_part'],'partition SM sets disagree')
    require(a['pairs']==b['pairs']==p['pairs'],'singleton and pooled TPC assignments disagree')
    rows=[]
    for part in range(len(a['control'])//2):
        t=a['tpc_by_part'][part]
        code=p['codes'][t]
        require(code==1+(17*part+5)%63,'pooled selection mismatch')
        rows.append(dict(partition=part,logical_tpc=t,sm_ids=sorted(a['sm_by_part'][part]),membership=code))
    mismatch=sum(any(i//2!=row['logical_tpc'] for i in row['sm_ids']) for row in rows)
    return dict(rows=rows,sm_count=len(a['control']),distinct_tpcs=len(a['pairs']),
                pooled_sm_counts=p['pool_sizes'],sm_div_two_disagreements=mismatch,
                consecutive_pairs=sum(row['sm_ids'][1]==row['sm_ids'][0]+1 for row in rows),
                launches=sum(r['launches'] for r in results.values()),
                activities=sum(r['activities'] for r in results.values()),
                samples=sum(r['samples'] for r in results.values()),
                selected_samples=sum(r['selected_samples'] for r in results.values()),
                arithmetic_errors=0,index_errors=0,entry_exit_id_changes=0,
                physical_gpc_tpc=None,confirmed_recovery=False)

def extract(path):
    m=json.loads((path/'meta.json').read_bytes())
    raw=(path/'output.jsonl').read_bytes()
    require(m['same_adapter'] is True and m['rc']==0 and
            hashlib.sha256(raw).hexdigest()==m['output_sha256'],'local run integrity')
    require(m['before']['device'].lower()=='0x268910de' and m['after']['device']==m['before']['device'],'device')
    return m['mode'],dict(driver=m['before']['driver'],build=m['build'],
                           temperatures_c=[m[stage]['temp_c'] for stage in ('before','after')],
                           observations=[json.loads(line) for line in raw.splitlines()])

def collect(folders):
    runs=dict(extract(f) for f in folders)
    return dict(scope="One AD102 2689 system. Only process-local context numbers and logical GPU indices. "
                      "No physical coordinates or chip identifiers inferred.",runs=runs,summary=summarize(runs))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--record',type=Path,nargs=4,metavar='RUN',help='build a new extract once from four private captures')
    group.add_argument('--check',action='store_true')
    parser.add_argument('--local',action='store_true',help='also match original captures in dumps')
    parser.add_argument('--file',type=Path,default=OUT,help='read or create a separate observation file')
    args=parser.parse_args()
    if args.record:
        data=collect(args.record)
        with args.file.open('x',encoding='utf8',newline='\n') as f:
            json.dump(data,f,indent=2)
            f.write('\n')
    saved=json.loads(args.file.read_bytes())
    summary=summarize(saved['runs'])
    require(saved['summary']==summary,'published summary differs')
    if args.local:
        files=[p.parent for p in (ROOT/'dumps').glob('green-*/meta.json')
               if json.loads(p.read_bytes()).get('rc')==0]
        for mode,r in saved['runs'].items():
            require(any(extract(f)==(mode,r) for f in files if
                    json.loads((f/'meta.json').read_bytes())['build']['exe_sha256']==r['build']['exe_sha256']),
                    'original run missing')
    print('CUDA replay',json.dumps({k:v for k,v in summary.items() if k!='rows'}))

if __name__=='__main__':
    main()
