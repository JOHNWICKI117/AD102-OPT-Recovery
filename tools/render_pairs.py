"""Build or check the standalone bilingual map using only the public CUDA summary."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "experiments/green-map.json"
REPORT = ROOT / "research/logical-pairs.html"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_rows(summary):
    rows = summary["rows"]
    require(type(rows) is list and len(rows) == 33, "expected 33 pairs")
    for r in rows:
        require(set(r) == {"partition", "logical_tpc", "sm_ids", "membership"}
                and type(r["sm_ids"]) is list and len(r["sm_ids"]) == 2
                and all(type(x) is int for x in
                        (r["partition"], r["logical_tpc"], *r["sm_ids"], r["membership"])),
                "invalid public row")
        a, b = r["sm_ids"]
        require(b == a + 1 and a % 2 == 0, "revisit pair index plot for non-adjacent SMs")
        require(r["membership"] == 1 + (17 * r["partition"] + 5) % 63, "invalid pool code")
    for key in ("partition", "logical_tpc"):
        require(sorted(r[key] for r in rows) == list(range(33)), "incomplete logical index set")
    require(sorted(sm for r in rows for sm in r["sm_ids"]) == list(range(66)), "SM overlap")
    counts = [2 * sum(bool(r["membership"] & (1 << b)) for r in rows) for b in range(6)]
    mismatches = sum(r["sm_ids"][0] // 2 != r["logical_tpc"] for r in rows)
    require(0 < mismatches < len(rows), "example needs a match and a mismatch")
    checks = dict(sm_count=66, distinct_tpcs=33, pooled_sm_counts=counts,
                  sm_div_two_disagreements=mismatches, consecutive_pairs=33,
                  arithmetic_errors=0, index_errors=0, entry_exit_id_changes=0,
                  confirmed_recovery=False, physical_gpc_tpc=None)
    for k, expected in checks.items():
        if k in summary:
            require(json.dumps(summary[k]) == json.dumps(expected), "summary changed: " + k)
    return sorted(rows, key=lambda r: r["partition"])


def render(summary):
    rows = checked_rows(summary)
    mismatch = sum(r["sm_ids"][0] // 2 != r["logical_tpc"] for r in rows)
    values = [f'<tr><td>{r["partition"]}</td><td>{r["logical_tpc"]}</td>'
              f'<td>{r["sm_ids"][0]}, {r["sm_ids"][1]}</td><td>{r["membership"]}</td></tr>'
              for r in rows]
    return (PAGE.replace("@ROWS@", json.dumps(rows, sort_keys=True, separators=(",", ":")))
            .replace("@MISMATCH@", str(mismatch)).replace("@TABLE@", "\n".join(values)))


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AD102 · Logical TPC and SM pairs | 逻辑 TPC 与 SM 配对</title>
<style>
:root{--paper:#f4f5ef;--ink:#112d32;--muted:#4e6767;--fine:#d3ddd7;--accent:#07775d;--lime:#c5f77a;--hot:#ffab77;
--mono:ui-monospace,"Cascadia Mono",Consolas,monospace;--sans:Inter,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif}
*{box-sizing:border-box}html{background:var(--paper);color:var(--ink);font:16px/1.45 var(--sans);font-variant-numeric:tabular-nums}
html[lang=en] [lang=zh],html[lang=zh] [lang=en]{display:none}body,h1,h2,h3,p{margin:0}
body{max-width:1350px;margin:auto;padding:0 clamp(13px,4vw,60px) 22px}
button,select{color:inherit;font:inherit;cursor:pointer;border:1px solid var(--fine);background:white;border-radius:7px;padding:7px 12px}
button:hover,select:hover{border-color:var(--accent)}
:focus-visible{outline:3px solid #d77435;outline-offset:3px;z-index:1}
.bar,.tools,.intro,.sectionhead,.legend,footer,.group{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}
.bar{padding:20px 0 16px;border-bottom:1px solid #bdccc4;font:600 12px var(--mono);letter-spacing:1.4px}
.logo{display:inline-flex;align-items:center;gap:11px}.logo svg{width:33px;height:23px}
.tag{font:600 11px var(--mono);letter-spacing:1.35px;text-transform:uppercase;color:var(--accent)}
.intro{margin:28px 0 25px;align-items:end;gap:20px}.intro p{color:var(--muted);max-width:690px;font-size:16px}
h1{font-weight:650;font-size:clamp(33px,4vw,58px);line-height:1.09;letter-spacing:-.048em;margin:7px 0 11px}
html[lang=zh] h1{letter-spacing:-.015em}.metric{min-width:215px;border-left:1px solid #b7c8be;padding:0 0 2px 23px}
.metric strong{font:600 46px/1.08 var(--mono);letter-spacing:-3px}.metric strong span{color:#66807d;font-size:27px;letter-spacing:-1px}
.metric small{display:block;font-size:14px}.metric i{display:block;height:7px;margin-top:9px;background:repeating-linear-gradient(90deg,transparent 0 calc(100% / 33 - 2px),var(--paper) calc(100% / 33 - 2px) calc(100% / 33)),linear-gradient(90deg,var(--accent) calc(@MISMATCH@ * 100% / 33),#b3c5bd 0)}
.board{display:grid;grid-template-columns:minmax(0,1fr) 295px;background:white;border:1px solid var(--fine);border-radius:17px;overflow:hidden;box-shadow:0 6px 18px #14333707}
.map{padding:22px;min-width:0}.tools{font-size:13px;gap:8px}.group{gap:5px}.group label{margin-right:6px}
.tools button[aria-pressed=true],#filters button[aria-pressed=true]{color:white;background:var(--ink);border-color:var(--ink)}
#grid{display:grid;grid-template-columns:repeat(11,minmax(0,1fr));gap:6px;margin:17px 0 13px}
.card{padding:9px 2px 8px;background:#f3f7f5;border-color:#dde6e1;display:grid;place-items:center;gap:4px;position:relative;font:500 12px/1.2 var(--mono)}
.card b{font-size:19px;letter-spacing:-.5px}.card .part{font-size:11px;color:var(--muted)}.card .sm{font-size:12px}
.card:hover{background:#e5f5eb;border-color:var(--accent)}
.card.same:after{position:absolute;right:5px;top:1px;content:"=";font-weight:700;color:var(--accent)}
.card.out{background:#fafbf9;color:#6f7f7a;border-color:#edf0ed}.card.out i{opacity:.33}
.card[aria-pressed=true]{background:var(--lime);color:var(--ink);border-color:#568b47;box-shadow:0 0 0 1px #568b47}
.card[aria-pressed=true] .part{color:var(--ink)}
.code{display:flex;gap:2px;margin:4px auto 0;justify-content:center}.code i{width:6px;height:5px;border-radius:1px;background:#d4e0dc}.code i.y{background:var(--accent)}
.card[aria-pressed=true] i{background:#9fcd69}.card[aria-pressed=true] i.y{background:var(--ink)}
.code i.pick{outline:1px solid currentColor;outline-offset:1px}
.legend{justify-content:flex-start;gap:5px 13px;font-size:12px;color:var(--muted)}
.legend span strong{font:600 12px var(--mono);color:var(--ink)}
.pool{border-top:1px solid var(--fine);padding-top:15px;margin-top:16px}.pool h2{font-size:15px}.pool p{font-size:12px;color:var(--muted)}
#filters{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px;margin:10px 0}
#filters button{padding:7px 0;font:600 13px var(--mono)}#filters small{display:block;font:12px var(--sans);margin-top:2px;opacity:.85}
aside{background:var(--ink);color:white;padding:21px 23px;display:flex;flex-direction:column;justify-content:space-between}
aside .tag{color:var(--lime)}#current{font:600 21px/1.35 var(--mono);letter-spacing:-.8px;margin:6px 0}
#equation{font:600 17px/1.4 var(--mono);color:var(--hot)}#equation.equal{color:var(--lime)}
aside p{color:#c3d6d6;font-size:12px;line-height:1.5}.bitmap{display:flex;gap:5px;margin:10px 0 5px}.bitmap b{flex:1;text-align:center;background:#29464a;color:#c9d8d6;border-radius:4px;padding:4px 0;font:500 14px var(--mono)}
.bitmap b.y{background:var(--lime);color:#173432}figure{margin:11px 0 0}figure svg{display:block;max-width:100%;width:247px;margin:auto}
svg text{fill:#c3d6d6;font:11px var(--mono)}.dot{fill:#eaf3f2;cursor:pointer}.dot.out{fill:#668180}.dot.picked{fill:var(--lime);stroke:#153337;stroke-width:2}
.dot:hover{stroke:var(--hot);stroke-width:3}figcaption{font-size:12px;color:#c3d6d6;line-height:1.4}
.sectionhead{margin:28px 0 12px}.sectionhead h2{font-size:23px;letter-spacing:-.65px}.methods{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px}
article{border-top:1px solid #bacbc1;padding-top:13px}article h3{font-size:16px;margin-bottom:6px}
article p,.limits p,footer{color:var(--muted);font-size:14px}article b{font:600 13px var(--mono);color:var(--accent);margin-right:7px}
.limits{padding:17px 20px;border-radius:9px;background:#e5ece5;margin:22px 0 16px;display:flex;align-items:baseline;gap:16px}
.limits h2{white-space:nowrap;font-size:15px}footer{font-size:12px}code{font-family:var(--mono);overflow-wrap:anywhere}
table{border-collapse:collapse;background:white;width:100%;font:14px var(--mono)}th,td{padding:6px;border:1px solid #c7d6cc;text-align:center}
@media(max-width:1150px){.map{padding:17px}.board{grid-template-columns:minmax(0,1fr) 262px}.card .sm{font-size:11px}.card b{font-size:17px}.code i{width:5px}aside{padding:18px}.intro p{max-width:580px}}
@media(max-width:1010px){.board{grid-template-columns:1fr}aside{display:grid;align-items:center;grid-template-columns:1fr 1fr;gap:28px;padding:20px 28px}figure{margin:0}figure svg{width:211px}.intro{display:block}.metric{display:flex;align-items:center;gap:15px;margin-top:12px;padding:0;border:0}.metric strong{font-size:30px;letter-spacing:-1px}.metric strong span{font-size:21px}.metric i{width:155px;margin:0}.intro p{max-width:none}}
@media(max-width:730px){.intro{margin:21px 0}.intro p{font-size:14px}.map{padding:12px}#grid{grid-template-columns:repeat(6,minmax(0,1fr));gap:5px}.methods{grid-template-columns:1fr;gap:14px}.limits{display:block}.limits h2{margin-bottom:6px}.tools button,.tools select{padding:7px 8px}#filters{gap:3px}#filters small{font-size:10px}.metric i,.bar .tag{display:none}aside{padding:16px;gap:14px}.bitmap b{padding:3px}.bar{letter-spacing:.4px}#current{font-size:18px}#equation{font-size:14px}}
@media(max-width:510px){#grid{grid-template-columns:repeat(5,minmax(0,1fr))}aside{grid-template-columns:1fr}figure svg{width:225px}.tag{font-size:10px}#filters small{font-family:var(--mono);font-size:9px}.card.same:after{right:2px}.group label{margin-right:1px}.metric{gap:10px}.metric small{font-size:13px}.card .sm{letter-spacing:-.5px}}
@media print{body{padding:0}.board,.methods,.limits{break-inside:avoid}.bar button,.tools,#filters,footer button{display:none}*{print-color-adjust:exact}h1{font-size:32px}.intro{margin:8px 0}.board{grid-template-columns:1fr}#grid{grid-template-columns:repeat(11,1fr)}.methods{grid-template-columns:repeat(3,1fr)}aside{display:grid;grid-template-columns:1fr 1fr;align-items:center}figure svg{width:160px}}
</style>
</head>
<body>
<header class="bar">
  <span class="logo"><svg viewBox="0 0 36 24" aria-hidden="true"><path fill="#112d32" d="M0 24 8 0h7L7 24zm10 0 8-24h7l-8 24z"/><path fill="#08775d" d="M20 24 28 0h7l-8 24z"/></svg>AD102 / FIELD NOTES</span>
  <div class="group"><span class="tag">CUDA · 10DE:2689</span><button id="language" type="button">中文</button></div>
</header>
<main>
<section class="intro">
 <div><div class="tag">Green contexts &nbsp; / &nbsp; 33 TPCs &nbsp; / &nbsp; 66 SMs</div>
 <h1><span lang="en">Logical TPC and SM pairs</span><span lang="zh">逻辑 TPC 与 SM 配对</span></h1>
 <p lang="en">Every pair has consecutive SM IDs. Dividing an SM ID by two and rounding down usually gives the wrong logical TPC on this GPU.</p>
 <p lang="zh">每对 SM 的编号都连续。但在这张卡上，用 SM 编号整除 2，通常得不到实际的逻辑 TPC 编号。</p></div>
 <div class="metric"><strong>@MISMATCH@<span> / 33</span></strong><small lang="en">pairs disagree with <code>SM // 2</code></small><small lang="zh">组与 <code>SM // 2</code> 的推算不同</small><i></i></div>
</section>
<noscript><p>Static data · 静态数据 · Membership bit 0 = pool 1</p>
<table><thead><tr><th>Partition</th><th>Logical TPC</th><th>SM IDs</th><th>Membership</th></tr></thead><tbody>@TABLE@</tbody></table></noscript>
<section class="board" id="interactive" hidden style="display:none">
 <div class="map">
  <div class="tools">
   <div class="group" id="sort" role="group" aria-label="Sort order">
    <label><span lang="en">Sort by</span><span lang="zh">排序</span></label>
    <button data-key="partition"><span lang="en">Partition</span><span lang="zh">分区</span></button>
    <button data-key="logical_tpc"><span lang="en">Logical TPC</span><span lang="zh">逻辑 TPC</span></button>
    <button data-key="sm_ids"><span lang="en">SM pair</span><span lang="zh">SM 对</span></button>
   </div>
   <div class="group"><label for="jump"><span lang="en">Find SM</span><span lang="zh">定位 SM</span></label><select id="jump"></select></div>
  </div>
  <div id="grid" role="group" aria-label="Partition map"></div>
  <div class="legend">
   <span><strong>P</strong> <span lang="en">Partition</span><span lang="zh">分区</span></span>
   <span><strong>T</strong> <span lang="en">Logical TPC</span><span lang="zh">逻辑 TPC</span></span>
   <span><strong>00·01</strong> <span lang="en">SM IDs</span><span lang="zh">SM 编号</span></span>
   <span><strong>=</strong> <span lang="en">Matches SM // 2</span><span lang="zh">与整除结果相同</span></span>
  </div>
  <div class="pool">
   <div class="tools"><h2><span lang="en">Highlight a pooled launch</span><span lang="zh">高亮一轮交叉实验</span></h2><p id="count" aria-live="polite"></p></div>
   <div id="filters" role="group" aria-label="Pooled launches"></div>
   <p lang="en">Read each strip left to right, from launch 1 to 6. A dark mark means the pair participated. Select a tile to inspect it.</p>
   <p lang="zh">每张卡片底部的六格从左到右对应第 1 至 6 轮，深色代表入选。点选卡片可查看两种编号的对应关系。</p>
  </div>
 </div>
 <aside>
  <div aria-live="polite">
   <div id="selected" class="tag"></div>
   <div id="current"></div>
   <div id="equation"></div>
   <p id="explain"></p>
   <div id="bits" class="bitmap"></div>
   <p id="code"></p>
  </div>
  <figure>
   <svg id="plot" viewBox="0 0 248 204" aria-hidden="true">
    <text x="10" y="11">TPC ↑</text><text x="180" y="200">SM // 2 →</text>
    <path d="M30 23V171H230M30 97H230M30 23H230M130 23V171M230 23V171" fill="none" stroke="#3c585b"/>
    <path d="M30 171L230 23" stroke="#ffab77" stroke-width="1.4" stroke-dasharray="4 4"/>
    <text x="9" y="27">32</text><text x="9" y="101">16</text><text x="15" y="174">0</text>
    <text x="27" y="186">0</text><text x="124" y="186">16</text><text x="223" y="186">32</text>
    <path id="cross" stroke="#c5f77a" stroke-width="1" opacity=".65" fill="none"/>
    <g id="dots"></g>
   </svg>
   <figcaption lang="en">One point per pair. Only points on the dashed line agree with the division rule.</figcaption>
   <figcaption lang="zh">每个点代表一对 SM。只有落在虚线上的点才符合整除规则。</figcaption>
  </figure>
 </aside>
</section>
<div class="sectionhead"><h2><span lang="en">How the pairs were checked</span><span lang="zh">三种交叉核对方法</span></h2>
<button id="csv" class="tag"><span lang="en">Export 33 rows ↓ CSV</span><span lang="zh">导出 33 行 ↓ CSV</span></button></div>
<section class="methods">
 <article><h3><b>01</b><span lang="en">Direct tracing</span><span lang="zh">正反序直接追踪</span></h3>
 <p lang="en">Each of 33 CUDA partitions used two SMs. A process-local context ID joined each kernel’s SM histogram to one CUPTI logical TPC mask. Reversing launch order reproduced every assignment.</p>
 <p lang="zh">33 个 CUDA 分区各含两个 SM。按进程内上下文编号，将每个核函数的 SM 直方图与 CUPTI 逻辑 TPC 掩码配对。颠倒启动顺序后全部配对保持一致。</p></article>
 <article><h3><b>02</b><span lang="en">Untraced control</span><span lang="zh">无追踪对照</span></h3>
 <p lang="en">Running without CUPTI activity tracing returned the same SM pair for each partition. This checks the partition-to-SM relationship only. Logical TPC IDs still require a traced run.</p>
 <p lang="zh">关闭 CUPTI 活动追踪后，每个分区观察到的 SM 对均相同。此方法只能复核分区与 SM 对的关系，无法单独确认逻辑 TPC 编号。</p></article>
 <article><h3><b>03</b><span lang="en">Six pooled launches</span><span lang="zh">六轮交叉重建</span></h3>
 <p lang="en">Six overlapping selections gave each logical TPC a distinct six-bit code. Matching the two SMs with the same code recovered all 33 pairs without consulting the direct pair table.</p>
 <p lang="zh">六组互有重叠的选择为每个逻辑 TPC 形成唯一的六位编码。仅匹配编码相同的两个 SM，即可独立重建全部 33 对，结果与直接追踪一致。</p></article>
</section>
<section class="limits">
 <h2><span lang="en">Evidence limits</span><span lang="zh">证据边界</span></h2>
 <p lang="en">These observations cover one AD102 device and one driver configuration. CUDA partition numbers and logical TPC IDs cannot establish physical GPC/TPC coordinates, fuse state, or recovery of disabled cores. The plot shows index values only.</p>
 <p lang="zh">样本仅来自一张 AD102 及一种驱动配置。分区号和逻辑 TPC 编号无法确定物理 GPC/TPC 坐标、熔丝状态或核心是否恢复。散点图仅展示编号关系。</p>
</section>
</main>
<footer><span>AD102 &nbsp; / &nbsp; Offline report · 离线报告</span><code>experiments/green-map.json → summary.rows</code></footer>
<script id="data" type="application/json">@ROWS@</script>
<script>
'use strict';
const $ = id => document.getElementById(id);
const rows = JSON.parse($('data').textContent);
const pad = n => String(n).padStart(2,'0');
const bits = [0,1,2,3,4,5];
const has = (r,b) => b < 0 || !!(r.membership & (1 << b));
const guess = r => Math.floor(r.sm_ids[0]/2);
const agrees = r => guess(r) === r.logical_tpc;
const x = r => 30 + 200*guess(r)/32;
const y = r => 171 - 148*r.logical_tpc/32;
let key='partition', selected=rows.find(r=>!agrees(r)), pool=-1, zh=false;
const label = (en,cn) => zh ? cn : en;
const ordered = () => {
  const value = r => key==='sm_ids' ? r.sm_ids[0] : r[key];
  return [...rows].sort((a,b)=>value(a)-value(b));
};
function paint() {
  const r=selected, [a,b]=r.sm_ids, t=r.logical_tpc;
  const matches=agrees(r), included=rows.filter(v=>has(v,pool));
  document.documentElement.lang=zh?'zh':'en';
  $('language').textContent=label('中文','English');
  for(const btn of $('sort').querySelectorAll('button'))
    btn.setAttribute('aria-pressed',String(btn.dataset.key===key));
  $('jump').value=String(r.partition);
  $('grid').innerHTML=ordered().map(v=>{
    const picked=v===r, [m,n]=v.sm_ids;
    const title='P'+pad(v.partition)+' · TPC '+v.logical_tpc+' · SM '+m+', '+n;
    const strip=bits.map(i=>'<i class="'+(has(v,i)?'y ':'')+(pool===i?'pick':'')+'"></i>').join('');
    return '<button data-p="'+v.partition+'" class="card '+(agrees(v)?'same ':'')+
      (has(v,pool)?'':'out')+'" aria-pressed="'+picked+'" title="'+title+'" aria-label="'+title+'">'+
      '<span class="part">P'+pad(v.partition)+'</span><b>T'+pad(v.logical_tpc)+'</b>'+
      '<span class="sm">'+pad(m)+'·'+pad(n)+'</span><span class="code">'+strip+'</span></button>';
  }).join('');
  $('filters').innerHTML=[-1,...bits].map(i=>{
    const count=2*rows.filter(v=>has(v,i)).length;
    return '<button data-pool="'+i+'" aria-pressed="'+(pool===i)+'">'+
      (i<0?label('All','全部'):i+1)+'<small>'+count+' SM</small></button>';
  }).join('');
  $('count').textContent=included.length+label(' pairs highlighted',' 对已高亮');
  $('selected').textContent=label('Partition ','分区 ')+pad(r.partition);
  $('current').textContent='SM '+pad(a)+'·'+pad(b)+' → TPC '+pad(t);
  $('equation').textContent=a+' // 2 = '+guess(r)+(matches?' = ':' ≠ ')+t;
  $('equation').classList.toggle('equal',matches);
  $('explain').textContent=matches ? label('The quotient matches the measured ID.','整除结果与实测编号一致。'):
      label('The quotient differs from the measured ID.','整除结果与实测编号不同。');
  $('bits').innerHTML=bits.map(i=>'<b class="'+(has(r,i)?'y':'')+'">'+Number(has(r,i))+'</b>').join('');
  $('code').textContent=label('Launches 1 → 6  ·  code ','第 1 → 6 轮  ·  十进制编码 ')+r.membership+
      label('  ·  bit 0 first','  ·  低位在左');
  $('cross').setAttribute('d','M30 '+y(r)+'H'+x(r)+'V171');
  $('dots').innerHTML=[...rows.filter(v=>v!==r),r].map(v=>
    '<circle data-p="'+v.partition+'" class="dot '+(v===r?'picked':has(v,pool)?'':'out')+
    '" cx="'+x(v)+'" cy="'+y(v)+'" r="'+(v===r?5.1:2.8)+'"><title>TPC '+v.logical_tpc+
    ' · SM '+v.sm_ids.join(', ')+'</title></circle>').join('');
}
function choose(p) {
  selected=rows[p];
  if(!has(selected,pool)) pool=-1;
  paint();
}
$('jump').innerHTML=[...rows].sort((a,b)=>a.sm_ids[0]-b.sm_ids[0]).map(v=>
  '<option value="'+v.partition+'">'+v.sm_ids.map(pad).join(' · ')+'</option>').join('');
$('jump').onchange=e=>choose(Number(e.target.value));
$('language').onclick=()=>{zh=!zh;paint();};
$('sort').onclick=e=>{
  const b=e.target.closest('button[data-key]');
  if(b){key=b.dataset.key;paint();}
};
$('filters').onclick=e=>{
  const b=e.target.closest('[data-pool]');
  if(!b) return;
  const i=Number(b.dataset.pool);
  pool=pool===i?-1:i;
  if(!has(selected,pool)) selected=ordered().find(r=>has(r,pool));
  paint();
  $('filters').querySelector('[data-pool="'+i+'"]').focus({preventScroll:true});
};
for(const id of ['grid','plot']) $(id).onclick=e=>{
  const hit=e.target.closest('[data-p]');
  if(!hit) return;
  choose(Number(hit.dataset.p));
  if(id==='grid') $('grid').querySelector('[data-p="'+selected.partition+'"]').focus({preventScroll:true});
};
$('csv').onclick=()=>{
  const csv=['partition,logical_tpc,sm_a,sm_b,membership,pool_1,pool_2,pool_3,pool_4,pool_5,pool_6',
    ...ordered().map(r=>[r.partition,r.logical_tpc,...r.sm_ids,r.membership,
      ...bits.map(i=>Number(has(r,i)))].join(','))].join('\r\n')+'\r\n';
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
  link.download='ad102-logical-pairs.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
paint();
$('interactive').hidden=false;
$('interactive').style.display='';
</script>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare without writing")
    args = parser.parse_args()
    html = render(json.loads(SOURCE.read_bytes())["summary"]).encode("utf-8")
    if args.check:
        if not REPORT.exists() or REPORT.read_bytes() != html:
            raise SystemExit("logical-pairs.html differs from public replay")
    else:
        REPORT.write_bytes(html)
    print("OK: logical-pairs.html, 33 logical TPCs, 66 SMs")


if __name__ == "__main__":
    main()
