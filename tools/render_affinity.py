"""Render a self-contained bilingual view of three public AD102 experiments."""
import argparse
import json
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "research/affinity.html"


def require(test, message):
    if not test:
        raise ValueError(message)


def integers(xs):
    return type(xs) is list and all(type(i) is int for i in xs)


def join(a, c, g):
    """Join by observed SM membership, never by a guessed ID formula or list position."""
    for source in (a, c):
        require(source["physical_gpc_numbers"] is None and source["confirmed_recovery"] is False,
                "review the physical interpretation before rendering")
    require(a["sm_count"] == g["sm_count"] == 66 and len(a["groups"]) == len(c["groups"]) == 6,
            "unexpected collection dimensions")
    clocks = c["groups"]
    require(all(integers(ids) and ids == sorted(set(ids)) and ids for ids in clocks)
            and clocks == sorted(clocks) and sorted(sm for ids in clocks for sm in ids) == list(range(66)),
            "clock groups must be ordered by minimum SM and cover 66 IDs once")
    pairs = {}
    for row in g["rows"]:
        t, ids = row["logical_tpc"], row["sm_ids"]
        require(type(t) is int and t not in pairs and integers(ids) and len(ids) == 2, "bad logical pair")
        pairs[t] = sorted(ids)
    require(sorted(pairs) == list(range(33)) and
            sorted(sm for ids in pairs.values() for sm in ids) == list(range(66)), "bad pair coverage")
    data = []
    for label, row in enumerate(sorted(a["groups"], key=lambda v: v["affinity"])):
        k, ids, tpcs = row["clock_group"], row["sm_ids"], row["logical_tpcs"]
        require(type(k) is int and 0 <= k < 6 and type(row["affinity"]) is int
                and row["affinity"] == label, "invalid group index")
        require(integers(ids) and sorted(ids) == clocks[k], "clock membership mismatch")
        require(integers(tpcs) and sorted(tpcs) == c["tpcs_by_clock_group"][k]
                and sorted(sm for t in tpcs for sm in pairs[t]) == sorted(ids), "TPC membership mismatch")
        data.append(dict(a=label, c=k, pairs=[[t, *pairs[t]] for t in sorted(tpcs)]))
    require(sorted(r["c"] for r in data) == list(range(6)), "non-bijective groups")
    require(sorted(len(r["pairs"]) for r in data) == [5, 5, 5, 6, 6, 6], "unexpected group sizes")
    observed = {sm: r["a"] for r in data for _, *pair in r["pairs"] for sm in pair}
    timed = {sm: i for i, group in enumerate(clocks) for sm in group}
    tests = [(observed[x] == observed[y]) == (timed[x] == timed[y])
             for x, y in combinations(range(66), 2)]
    require(len(tests) == c["sm_pairs_tested"] and all(tests)
            and a["sm_clock_disagreements"] == 0 and c["logical_tpcs_straddling_groups"] == [],
            "pair relation mismatch")
    require(a["clock_launches"] == c["launches"] and c["blocks_retained"] == c["launches"] * 66,
            "clock totals inconsistent")
    fields = {key: src[key] for src, keys in (
        (a, ("affinity_launches", "lane_controls", "affinity_threads", "control_threads")),
        (c, ("launches", "blocks_recorded", "blocks_retained"))
    ) for key in keys}
    require(all(type(v) is int and v > 0 for v in fields.values())
            and fields["blocks_retained"] <= fields["blocks_recorded"], "bad statistics")
    return data, {**fields, "tested": len(tests)}


def render():
    def summary(name):
        return json.loads((ROOT / "experiments" / (name + ".json")).read_bytes())["summary"]

    groups, stats = join(summary("affinity"), summary("clock-groups"), summary("green-map"))
    table = [f"<tr><td>A{r['a']}</td><td>C{r['c']}</td><td>{t}</td><td>{x}, {y}</td></tr>"
             for r in groups for t, x, y in r["pairs"]]
    html = PAGE.replace("@groups@", json.dumps(groups, separators=(",", ":")))
    html = html.replace("@table@", "\n".join(table))
    for name, value in stats.items():
        html = html.replace("@" + name + "@", format(value, ","))
    return html.encode("utf-8")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AD102 · SM affinity and clock groups / SM 归属与时钟分组</title>
<style>
:root{--paper:#f6f6f0;--ink:#102f33;--muted:#496560;--line:#d2dfd7;--green:#05634f;--mint:#c4f687;--row:65px;
--mono:ui-monospace,"Cascadia Mono",Consolas,monospace;--sans:Inter,"Segoe UI","Microsoft YaHei",Arial,sans-serif}
*{box-sizing:border-box}html{background:var(--paper);color:var(--ink);font:16px/1.48 var(--sans);font-variant-numeric:tabular-nums}
body,h1,h2,h3,p{margin:0}body{margin:auto;padding:0 clamp(12px,4vw,52px) 20px;max-width:1260px}
html[lang=en] [lang=zh],html[lang=zh] [lang=en]{display:none}
button,select{border:1px solid var(--line);color:inherit;font:inherit;border-radius:6px;background:white;padding:6px 10px;cursor:pointer}
button:hover,select:hover{border-color:var(--green)}:focus-visible{outline:3px solid #e96e35;outline-offset:2px;z-index:1}
.mast,.flex,.hero,.tools,.legend,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.mast{font:600 12px var(--mono);letter-spacing:1.1px;padding:17px 0;border-bottom:1px solid #becdc4}
.mast svg{width:33px;height:23px}.meta,.kicker{font:600 11px var(--mono);letter-spacing:1.25px;text-transform:uppercase;color:var(--green)}
.hero{align-items:flex-end;margin:25px 0 21px;gap:18px}
h1{font-size:clamp(33px,4.15vw,57px);font-weight:660;letter-spacing:-.047em;line-height:1.09;margin:7px 0 10px}
html[lang=zh] h1{letter-spacing:-.015em}.hero p{color:var(--muted);max-width:690px}
.stat{border-left:1px solid #b9cbc2;padding-left:20px;min-width:195px}.stat strong{font:600 40px var(--mono);letter-spacing:-2px;line-height:1.12;color:var(--green)}
.stat small{display:block;font-size:13px;color:var(--muted);margin-top:4px}.stat strong span{font-size:27px;letter-spacing:-1px}
.bound{display:flex;align-items:center;gap:12px;font-size:14px;color:#654223;background:#f5e8d4;padding:11px 15px;border-radius:9px;margin:0 0 16px}
.bound b{white-space:nowrap}.bound:before{content:"";display:block;flex:none;background:#af652c;border-radius:3px;width:4px;align-self:stretch}
.board{border-radius:15px;border:1px solid #d8e0d9;background:white;overflow:hidden;box-shadow:0 5px 20px #1a3b3306}
.tools{background:var(--ink);color:#e1f3eb;padding:15px 20px;gap:13px;font-size:13px}
.tools .flex{gap:7px}.tools select{color:var(--ink);font:600 16px var(--mono);background:var(--mint);border-color:var(--mint)}
#relation{color:white;font:600 16px var(--mono);letter-spacing:-.35px}#relation strong{color:var(--mint)}
.tools button{background:#21454a;border-color:#51716f}.tools button[aria-pressed=true]{background:white;color:var(--ink);border-color:white}
#bodymap{margin:13px 20px 0}.head,.matrix{display:grid;grid-template-columns:minmax(0,1fr) clamp(146px,22%,250px)}
.head{font-size:12px;color:var(--muted);margin-bottom:7px}.head>span:last-child{text-align:right}
.matrix{position:relative}.lane{height:var(--row);display:flex;align-items:center;border-top:1px solid #e0e7e2}
.left{width:80px;flex:none;text-align:left;font:600 17px var(--mono);border:0;padding:6px 8px;background:transparent}
.left small{display:block;font:12px var(--mono);color:var(--muted);margin-top:4px}
.pairs{display:flex;flex-wrap:wrap;align-items:center;flex:1;gap:6px;min-width:0}
.tpc{flex:1;display:grid;grid-template-columns:1fr 1fr;background:#f2f6f3;padding:2px 4px 4px;gap:2px 4px;border-radius:7px;border:1px solid transparent;min-width:0}
.tpc span{text-align:center;grid-column:1/-1;color:var(--muted);font:11px/16px var(--mono);letter-spacing:.3px}
.tpc button{border:1px solid transparent;background:transparent;font:600 14px/19px var(--mono);padding:2px 0;border-radius:4px}
.active .left,.left:hover{color:var(--green);background:#e1f5df}.active .tpc{background:#e1f5df}.tpc.picked{border-color:var(--green)}
.tpc button[aria-pressed=true]{background:var(--green);color:white}.picked button[aria-pressed=false]{background:var(--mint);color:var(--ink)}
.tpc button:hover{border-color:var(--green)}
#links{position:relative;display:grid;grid-template-columns:minmax(0,1fr) 68px}
#links svg{display:block;width:100%;height:calc(6 * var(--row));overflow:visible}
path.flow{stroke:#abc2b8;fill:none;stroke-width:4;vector-effect:non-scaling-stroke}
path.on{stroke:var(--green);stroke-width:6}path.back{stroke:white;stroke-width:11}
#clocks{display:grid;grid-template-rows:repeat(6,var(--row));align-items:center}
#clocks button{font:600 17px var(--mono);padding:9px 0;background:#f2f6f3;border-color:#dae4df}
#clocks button[aria-pressed=true]{background:var(--green);border-color:var(--green);color:white}#clocks button:hover{border-color:var(--green)}
.legend{justify-content:flex-start;border-top:1px solid var(--line);padding:13px 0;margin-top:3px;font-size:12px;color:var(--muted);gap:4px 18px}
.legend b{color:var(--ink)}.legend i{display:inline-block;width:10px;height:10px;background:var(--green);border-radius:2px;margin-right:4px}.legend i.light{background:var(--mint);border:1px solid #98c86a}
h2{font-size:23px;letter-spacing:-.6px;margin:24px 0 10px}
.methods{display:grid;grid-template-columns:repeat(3,1fr);gap:24px}
article{border-top:1px solid #b3c6ba;padding-top:12px}h3{font-size:16px;font-weight:650;margin-bottom:5px}
article p,details{color:var(--muted);font-size:14px}.methods h3 b{font:600 13px var(--mono);color:var(--green);margin-right:8px}
code{font-family:var(--mono);overflow-wrap:anywhere}details{padding:13px 16px;margin:19px 0;background:#e7eee6;border-radius:8px}summary{cursor:pointer;color:var(--ink);font-weight:600}details p{margin-top:8px}
footer{font:11px var(--mono);color:var(--muted)}table{width:100%;text-align:center;border-collapse:collapse}th,td{border:1px solid var(--line);padding:5px}
@media(max-width:1025px){.hero{display:block}.stat{display:flex;align-items:center;gap:14px;margin-top:12px;border:0;padding:0}.stat strong{font-size:27px}.stat strong span{font-size:22px}.stat small{margin:0}.hero p{max-width:none}#bodymap{margin:12px 13px 0}.left{width:66px;padding:5px}.pairs{gap:4px}.head,.matrix{grid-template-columns:minmax(0,1fr) 145px}#links{grid-template-columns:minmax(0,1fr) 53px}.tools{padding:12px 14px}.tools button{padding:6px 7px}#relation{font-size:15px}}
@media(max-width:770px){:root{--row:110px}.head,.matrix{grid-template-columns:minmax(0,1fr) 96px}#links{grid-template-columns:minmax(0,1fr) 40px}.tpc{flex:0 0 calc((100% - 8px)/3);gap:1px;padding:1px 3px 2px}.pairs{justify-content:center}.left{width:54px}.left small{font-size:10px}#clocks button{font-size:14px}.head{font-size:11px}.methods{grid-template-columns:1fr;gap:13px}.tools{gap:9px}#relation{order:3;width:100%}.hero p,.bound{font-size:14px}.bound{display:block;border-left:3px solid #af652c;padding:9px 11px}.bound b{margin-right:5px}.mast .meta{display:none}.mast{letter-spacing:.5px}}
@media(max-width:470px){#bodymap{margin:9px 7px 0}.head,.matrix{grid-template-columns:minmax(0,1fr) 71px}#links{grid-template-columns:minmax(0,1fr) 32px}.head{font-size:10px}.left{width:40px;padding:4px 0;font-size:14px}.left small{font-size:9px}.tpc button{font-size:12px}.tpc span{font-size:10px}.tools{padding:10px;font-size:12px}.tools .flex{gap:4px}.tools button{padding:5px}.tools select{font-size:14px;padding:4px}.meta{font-size:10px}.hero{margin:17px 0}.stat{gap:10px}.stat small{font-size:12px}#relation{font-size:14px}.mast{font-size:11px}.mast svg{width:24px}}
@media print{body{padding:0}*{print-color-adjust:exact}.board,.methods,article{break-inside:avoid}.mast button,.tools .flex{display:none}h1{font-size:30px}.methods{grid-template-columns:repeat(3,1fr)}.hero{margin:8px 0}.hero p,article p,.bound{font-size:12px}:root{--row:65px}.tpc{flex:1}.left small{font-size:10px}}
</style>
<noscript><style>.interactive{display:none}</style></noscript>
</head>
<body>
<header class="mast">
 <div class="flex"><svg viewBox="0 0 36 24" aria-hidden="true"><path fill="#102f33" d="M0 24 8 0h7L7 24zm10 0 8-24h7l-8 24z"/><path fill="#08775d" d="M20 24 28 0h7l-8 24z"/></svg>AD102 / FIELD NOTES</div>
 <div class="flex"><span class="meta">10de:2689 · SINGLE DEVICE</span><button id="language" class="interactive">中文</button></div>
</header>
<main>
<section class="hero">
 <div>
  <div class="kicker">SR_AFFINITY &nbsp; / &nbsp; CUDA &nbsp; / &nbsp; CUPTI</div>
  <h1><span lang="en">Six affinity groups, 66 SMs</span><span lang="zh">66 个 SM 的六个归属组</span></h1>
  <p lang="en">Clock readings grouped the SMs without using affinity labels. Both methods gave exactly the same six sets, even though the labels differ.</p>
  <p lang="zh">只用时钟读数完成分组后，再比对实测 affinity 标签。两种方法得到的六组成员完全一致，组号顺序不同。</p>
 </div>
 <div class="stat"><strong>0<span> / @tested@</span></strong><small lang="en">SM pairs disagree on group membership</small><small lang="zh">对 SM 的同组判定存在分歧</small></div>
</section>
<div class="bound">
 <b lang="en">Physical GPC IDs remain unknown.</b><b lang="zh">物理 GPC 编号仍然未知。</b>
 <span lang="en">Values 0–5 are observed affinity labels. They cannot identify disabled units, fuse state or core recovery.</span>
 <span lang="zh">0–5 是实测 affinity 标签，无法据此定位被屏蔽单元、判断熔丝状态或证明核心恢复。</span>
</div>
<noscript><table><thead><tr><th>Affinity</th><th>Clock group</th><th>CUPTI TPC</th><th>SM IDs</th></tr></thead><tbody>@table@</tbody></table></noscript>
<section class="board interactive" aria-label="Affinity and clock membership">
 <div class="tools">
  <div class="flex"><label for="select"><span lang="en">Select SM</span><span lang="zh">选择 SM</span></label><select id="select"></select></div>
  <div id="relation" aria-live="polite"></div>
  <div class="flex"><span lang="en">Order by</span><span lang="zh">排序</span>
   <button id="a"><span lang="en">Affinity</span><span lang="zh">归属标签</span></button>
   <button id="c"><span lang="en">Clock</span><span lang="zh">时钟组</span></button>
  </div>
 </div>
 <div id="bodymap">
  <div class="head">
   <span><span lang="en">Affinity · logical TPC · select either SM below a TPC</span><span lang="zh">归属标签 · 逻辑 TPC · 可点选下方任一 SM</span></span>
   <span><span lang="en">Clock groups</span><span lang="zh">时钟组</span></span>
  </div>
  <div class="matrix">
   <div id="rows"></div>
   <div id="links">
    <svg viewBox="0 0 100 600" preserveAspectRatio="none" aria-hidden="true" id="ribbons"></svg>
    <div id="clocks"></div>
   </div>
  </div>
  <div class="legend">
   <span><i></i><span lang="en">Selected SM</span><span lang="zh">已选 SM</span></span>
   <span><i class="light"></i><span lang="en">Paired SM</span><span lang="zh">同对 SM</span></span>
   <span><b>A</b> · SR_AFFINITY</span>
   <span><b>C</b> · <span lang="en">clock group, ordered by lowest SM ID</span><span lang="zh">按组内最小 SM 编号升序排列的时钟组</span></span>
  </div>
 </div>
</section>
<h2><span lang="en">Three ways to read the map</span><span lang="zh">三份证据如何对应</span></h2>
<section class="methods">
 <article><h3><b>01</b><span lang="en">Measured affinity</span><span lang="zh">实测归属标签</span></h3>
 <p lang="en">@affinity_launches@ affinity launches recorded @affinity_threads@ threads. Another @lane_controls@ launches used lane IDs as a control across @control_threads@ threads. Three labels covered 10 SMs each and three covered 12 each.</p>
 <p lang="zh">@affinity_launches@ 次归属测量共 @affinity_threads@ 个线程。另有 @lane_controls@ 次对照，用 @control_threads@ 个线程核对线程束内的 lane 编号。三组各有 10 个 SM，另三组各有 12 个。</p></article>
 <article><h3><b>02</b><span lang="en">Logical TPC pairs</span><span lang="zh">逻辑 TPC 配对</span></h3>
 <p lang="en">CUPTI supplied logical TPC labels for CUDA green contexts. Kernel observations linked two SM IDs to each label. All 33 pairs stayed together in both groupings.</p>
 <p lang="zh">CUPTI 提供 CUDA 绿色上下文的逻辑 TPC 标签，核函数读数为每个标签匹配两个 SM。33 对在两种分组中均未被拆开。</p></article>
 <article><h3><b>03</b><span lang="en">Timing alone</span><span lang="zh">独立时钟分组</span></h3>
 <p lang="en">@launches@ launches recorded @blocks_recorded@ thread blocks. The timing analysis retained one interval per SM per launch, @blocks_retained@ in total. Interval overlap produced six groups before any label comparison.</p>
 <p lang="zh">@launches@ 次启动记录 @blocks_recorded@ 个线程块。每轮每个 SM 保留一个时间区间，共 @blocks_retained@ 个区间。先按区间交集分出六组，再与标签比对。</p></article>
</section>
<details><summary><span lang="en">Terms, comparison and limits</span><span lang="zh">术语、对比与局限</span></summary>
 <p lang="en">SM means streaming multiprocessor. Each logical thread processing cluster (TPC) in these observations has two SMs. An affinity label may identify a group within a graphics processing cluster (GPC). Its physical meaning on this board is unverified.</p>
 <p lang="zh">SM 为流式多处理器。此样本中每个逻辑线程处理簇（TPC）对应两个 SM。归属标签可能反映图形处理簇（GPC）的分组，但芯片物理位置尚未核实。</p>
 <p lang="en">Each line joins identical sets of SM IDs. For each of the 66 × 65 ÷ 2 unordered pairs, we compared whether the two SMs shared a group. These comparisons use one GPU. They do not represent independent devices. Interval overlap cannot prove simultaneous execution.</p>
 <p lang="zh">每条连线连接成员完全相同的两组。对 66 × 65 ÷ 2 个无序 SM 对，分别检查两种方法是否给出相同的同组判定。所有比较来自同一张卡。时间区间有交集也不足以证明精确同时执行。</p>
 <p><code>experiments/affinity.json · experiments/green-map.json · experiments/clock-groups.json</code></p>
</details>
</main>
<footer><span>AD102 &nbsp; / &nbsp; Offline report · 离线报告</span><code>python -B tools/render_affinity.py --check</code></footer>
<script id="data" type="application/json">@groups@</script>
<script>
'use strict';
const $=id=>document.getElementById(id);
const groups=JSON.parse($('data').textContent);
const pad=n=>String(n).padStart(2,'0');
const lookup=[];
for(const row of groups) for(const [t,l,r] of row.pairs) {
  lookup[l]={row,t,other:r};
  lookup[r]={row,t,other:l};
}
let selected=0,order='a',zh=false;
function paint(){
  const {row,t,other}=lookup[selected];
  document.documentElement.lang=zh?'zh':'en';
  $('language').textContent=zh?'English':'中文';
  $('select').value=String(selected);
  for(const k of ['a','c']) $(k).setAttribute('aria-pressed',String(order===k));
  $('relation').innerHTML='<strong>SM '+pad(selected)+'</strong> + '+pad(other)+
    ' → TPC '+pad(t)+' · A'+row.a+' ↔ C'+row.c;
  const ordered=[...groups].sort((x,y)=>x[order]-y[order]);
  const tile=(v,n)=>'<button data-sm="'+n+'" aria-pressed="'+(selected===n)+
    '" aria-label="SM '+n+' · TPC '+lookup[n].t+' · A'+v.a+' · C'+v.c+'">'+pad(n)+'</button>';
  $('rows').innerHTML=ordered.map(v=>{
    const cards=v.pairs.map(([id,l,r])=>
      '<div class="tpc '+(id===t?'picked':'')+'"><span>TPC '+pad(id)+'</span>'+
      tile(v,l)+tile(v,r)+'</div>').join('');
    return '<div class="lane '+(v===row?'active':'')+'"><button class="left" data-a="'+v.a+
      '" aria-pressed="'+(v===row)+'">A'+v.a+'<small>'+v.pairs.length*2+' SM</small></button>'+
      '<div class="pairs">'+cards+'</div></div>';
  }).join('');
  const path=(v,cls)=>{
    const y=100*ordered.indexOf(v)+50,z=100*v.c+50;
    return '<path class="flow '+cls+'" d="M0 '+y+' C42 '+y+' 58 '+z+' 100 '+z+'"/>';
  };
  $('ribbons').innerHTML=groups.filter(v=>v!==row).map(v=>path(v,'')).join('')+path(row,'back')+path(row,'on');
  $('clocks').innerHTML=[...groups].sort((a,b)=>a.c-b.c).map(v=>
    '<button data-c="'+v.c+'" aria-pressed="'+(row===v)+'" aria-label="C'+v.c+' · A'+v.a+'">C'+v.c+'</button>').join('');
}
$('select').innerHTML=lookup.map((_,i)=>'<option value="'+i+'">'+pad(i)+'</option>').join('');
$('select').onchange=e=>{selected=Number(e.target.value);paint();};
$('language').onclick=()=>{zh=!zh;paint();};
for(const key of ['a','c']) $(key).onclick=()=>{order=key;paint();};
$('bodymap').onclick=e=>{
  const hit=e.target.closest('button');
  if(!hit) return;
  const key=['sm','a','c'].find(k=>k in hit.dataset);
  if(!key) return;
  const value=Number(hit.dataset[key]);
  if(key==='sm') selected=value;
  else {
    const row=groups.find(v=>v[key]===value);
    if(row!==lookup[selected].row) selected=Math.min(...row.pairs.flatMap(p=>p.slice(1)));
  }
  paint();
  $('bodymap').querySelector('[data-'+key+'="'+value+'"]').focus({preventScroll:true});
};
paint();
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="read and verify without writing")
    args = parser.parse_args()
    content = render()
    if args.check:
        if not TARGET.is_file() or TARGET.read_bytes() != content:
            raise SystemExit("affinity.html differs from the three public summaries")
    else:
        TARGET.write_bytes(content)
    print("OK: 66 SMs, 33 logical TPCs, six matched groups, 2145 pair comparisons")


if __name__ == "__main__":
    main()
