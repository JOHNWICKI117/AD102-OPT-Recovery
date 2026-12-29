"""Compare raw observed STATUS transitions without using a layer model as the outcome."""
from pathlib import Path
import csv,json,argparse,hashlib

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'experiments/status-transitions.json'
COMM=ROOT/'references/community'
def read_json(p):
    return json.loads(p.read_bytes())
def need(test,why):
    if not test: raise ValueError(why)
def compare(pre,post,groups=12,width=6):
    """pre and post must be paired by the data provider. Never infer device identity here."""
    need(type(groups) is int and groups in (3,12) and type(width) is int and width==6,
         'unsupported geometry')
    required={'STATUS','OPT','CTRL'}
    plane={'STATUS','OPT','CTRL','RECONF','OVR','DISABLE_CP','DEFECTIVE'}
    masks={'STAT_GPC','OPT_GPC_DISABLE','OPT_GPC_DEFECTIVE'}
    need(isinstance(pre,dict) and isinstance(post,dict),'expected paired evidence dictionaries')
    need(set(pre)==set(post) and required<=set(pre),'unequal or missing evidence planes')
    need(set(pre)<=plane|masks,'unknown evidence plane')
    for data in (pre,post):
        for key in plane.intersection(data):
            words=data[key]
            need(isinstance(words,(list,tuple)) and len(words)==groups and
                 all(type(x) is int and 0<=x<1<<width for x in words),'invalid '+key)
        for key in masks:
            if key in data:need(type(data[key]) is int and 0<=data[key]<1<<groups,'invalid '+key)
    rows=[]; anomalies=[];changes=[];excluded=[]
    def bit(d,k,g,t):
        return (d[k][g]>>t)&1 if k in d else None
    for g in range(groups):
        group_known='STAT_GPC' in pre
        if group_known and ((pre['STAT_GPC']|post['STAT_GPC'])>>g)&1:
            if ((pre['STAT_GPC']^post['STAT_GPC'])>>g)&1 or pre['STATUS'][g]!=post['STATUS'][g]:
                excluded.append(g)
            continue
        if not group_known and (pre['STATUS'][g]==(1<<width)-1 or post['STATUS'][g]==(1<<width)-1):
            excluded.append(g);continue
        for t in range(width):
            loc=f'GPC{g}.TPC{t}'
            a,b=[{k:bit(x,k,g,t) for k in sorted(plane)} for x in (pre,post)]
            # First record observed status. Predictions never gate this list.
            if a['STATUS']!=b['STATUS']:
                changes.append(dict(slot=loc,was_off=a['STATUS'],now_off=b['STATUS']))
            if a['STATUS']:
                if a['DEFECTIVE'] or a['DISABLE_CP']:kind='protected'
                elif a['CTRL']: kind='control_or_mixed'
                elif a['OPT'] and a['RECONF']: kind='mixed'
                elif a['OPT']:kind='OPT'
                elif a['RECONF']: kind='RECONF'
                else: kind='unclassified'
                rows.append(dict(slot=loc,before_class=kind,before=a,after=b,
                                 status_became_active=b['STATUS']==0,opt_changed=a['OPT']!=b['OPT'],
                                 protection_known=a['DEFECTIVE'] is not None and a['DISABLE_CP'] is not None,
                                 reconf_known=a['RECONF'] is not None))
            for time,obs in enumerate((a,b)):
                if obs['RECONF'] is None or obs['OVR'] is None:continue
                predicted=obs['OPT']|obs['CTRL']|(obs['RECONF']&(1-obs['OVR']))
                if predicted!=obs['STATUS']:
                    anomalies.append(dict(phase=['before','after'][time],slot=loc,observed=obs['STATUS'],predicted=predicted))
    subset=lambda cat: [r for r in rows if r['before_class']==cat]
    return dict(cells=rows,status_changes=changes,model_exceptions=anomalies,excluded_or_changed_whole_groups=excluded,
                group_mask_supplied='STAT_GPC' in pre,
                counts={cat:dict(observed=len(subset(cat)),status_became_active=sum(r['status_became_active'] for r in subset(cat)),
                                 opt_changed=sum(r['opt_changed'] for r in subset(cat))) for cat in ('OPT','RECONF')},
                active_by_status=[sum(width-s.bit_count() for g,s in enumerate(d['STATUS'])
                                      if not (d.get('STAT_GPC',0)>>g)&1) for d in (pre,post)])
def load_a(stage):
    meta=read_json(ROOT/'experiments/community-a.json')['sources'][stage]
    f=COMM/f'community-a-{stage}.csv'
    need(hashlib.sha256(f.read_bytes()).hexdigest()==meta['csv_sha256'],'A changed')
    with f.open(encoding='ascii') as fp:
        rows=list(csv.DictReader(fp))
    need([int(r['GPC']) for r in rows]==list(range(12)),'GPC ordering')
    return {key:[int(r[key]) for r in rows] for key in ('OPT','CTRL','OVR','RECONF','STATUS')}
def report():
    a=compare(load_a('before'),load_a('after'))
    cdata=read_json(COMM/'c-paired.json')['files']
    need(cdata[2]['raw']==cdata[4]['raw'],'C post states differ')
    c=compare(cdata[0]['raw'],cdata[2]['raw'])
    # Published TU106 excerpt, readbacks at lines 25 and 34. No invented RECONF/DEF values.
    t=compare({'OPT':[1]*3,'CTRL':[0]*3,'STATUS':[1]*3},
              {'OPT':[0]*3,'CTRL':[0]*3,'STATUS':[0]*3},groups=3)
    return dict(question='At each previously STATUS-off position, what did STATUS report later?',
                limits='Positions are not independent trials. No claim of functioning hardware. Missing planes are null.',
                sources={'A':'experiments/community-a.json','C':'references/community/c-paired.json',
                    'T':'https://github.com/physicsdolphin/nv-uefi-unlocker/blob/3a2144d24ebd7118f0087cd62a22d58d1f9511b3/docs/evidence/tu106-1f11-windows-tpc-1225/README.md#L22-L36',
                    'T_readme_git_blob':'01158337e9f17d6bbe235d31ea8c6d10fa1897a7'},
                results={'T':t,'A':a,'C':c})
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    opt=ap.parse_args()
    data=report()
    encoded=(json.dumps(data,indent=2)+'\n').encode()
    if opt.check: need(OUTPUT.read_bytes()==encoded,'paired status results changed')
    else: OUTPUT.write_bytes(encoded)
    for key,r in data['results'].items(): print(key,r['counts'],r['active_by_status'],r['model_exceptions'])
