"""Build a portable, script-free AD102 evidence explorer from two redacted summaries."""
import argparse
import json
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "research/evidence.html"
RECORD_IDS = ("H", "S", "C", "M1", "M2", "M3", "M4", "N3", "N4", "N5", "N6", "N7")
PLANES = ("STATUS", "OPT", "RECONF", "OVR", "CTRL", "DEFECTIVE", "DISABLE_CP")
NAMES = {"T": "Turing · TU106", "A": "Ada · AD102", "C": "Ada · AD102"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def link(url, text):
    parts = urlsplit(url)
    require(parts.scheme == "https" and parts.netloc == "github.com", "unapproved citation host")
    return f'<a href="{escape(url)}" rel="noreferrer">{escape(text)}</a>'


def validate(lay, paired):
    records, groups = lay["records"], lay["mask_groups"]
    require(set(records) == set(RECORD_IDS) and len(groups) == lay["distinct_masks"] == 7,
            "layout sample set changed")
    require(sorted(sum(groups.values(), [])) == sorted(records), "unexpected duplicate source")
    physical = set()
    for mask, ids in groups.items():
        active = [g for g in range(12) if not int(mask, 16) & (1 << g)]
        require(0 <= int(mask, 16) < 4096 and len(active) == 6, "invalid group mask")
        for name in ids:
            entry = records[name]
            require(entry["group_disable"] == mask and active == entry["active_gpcs"], name)
            for field, positions in (("opt", [[0, 0], [1, 0]]), ("reconf", [[2, 0]])):
                coords = entry[f"{field}_physical_gpc_tpc"]
                require(entry[f"{field}_rank_tpc"] == positions and
                        coords == [[active[r], t] for r, t in positions],
                        "Unexpected placement. Review the narrative before rendering.")
            physical.add(tuple(active[:3]))
    require(len(physical) == lay["distinct_physical_cut_layouts"] == 6, "physical layout count")
    require(not lay["counterexamples"], "new evidence requires review")
    require(set(paired["results"]) == set(NAMES), "unexpected transition source set")
    for name, result in paired["results"].items():
        cells = result["cells"]
        require(len({c["slot"] for c in cells}) == len(cells) == 3, "slot count")
        expected = [(1, 0)] * 3 if name == "T" else [(1, 1), (1, 1), (1, 0)]
        require([(c["before"]["STATUS"], c["after"]["STATUS"]) for c in cells] == expected, name)
        for cell in cells:
            for side in ("before", "after"):
                require(all(cell[side][k] in (0, 1, None) for k in PLANES), "invalid plane")
            require(cell["before_class"] == ("OPT" if cell["before"]["OPT"] else "RECONF"),
                    "unknown starting class")
            require(cell["status_became_active"] == (cell["after"]["STATUS"] == 0),
                    "transition flag mismatch")


def ids_html(ids):
    return " ".join(f'<span class="{"proxy" if len(s) > 1 else "direct"}">{s}</span>' for s in ids)


def matrix(lay, ranked):
    labels = [f"R{r}" for r in range(6)] if ranked else list(map(str, range(12)))
    headers = "".join(f'<th scope="col">{k}</th>' for k in labels)
    rows = []
    for mask, ids in lay["mask_groups"].items():
        record = lay["records"][ids[0]]
        active = record["active_gpcs"]
        proxy = not any(len(x) == 1 for x in ids)
        cells = []
        kinds = {p: kind for key, kind in (("opt", "OPT"), ("reconf", "REC"))
                 for p, _ in record[f"{key}_physical_gpc_tpc"]}
        for g in active if ranked else range(12):
            kind = kinds.get(g, "other" if g in active else "off")
            label = {"off": "×", "other": "·"}.get(kind, kind)
            sub = f'<small>G{g}</small>' if ranked else ""
            info = (f"GPC{g} · rank {active.index(g)}" if g in active else f"GPC{g} · whole group off")
            cells.append(f'<td class="{kind}" title="{info}">{label}{sub}</td>')
        rows.append(f'<tr class="{"partial" if proxy else "observed"}"><th scope="row">{mask}</th>'
                    + "".join(cells) + f'<td class="ids">{ids_html(ids)}</td></tr>')
    variant = "ranked" if ranked else "physical"
    caption = ("Enabled GPCs, in ascending order. G labels preserve physical indices."
               if ranked else "Physical GPC index, from 0 to 11. Each cell describes TPC0 only.")
    return f"""<div class="view {variant}"><p>{caption}</p>
    <div class="scroll" tabindex="0" role="region" aria-label="{caption}">
    <table class="map"><thead><tr><th>Mask</th>{headers}<th>Sources</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div></div>"""


def transition_tables(paired):
    rows, raw = [], []
    for name in NAMES:
        obs = paired["results"][name]
        for j, cell in enumerate(obs["cells"]):
            p, q = cell["before"], cell["after"]
            status = "changed" if cell["status_became_active"] else "unchanged"
            kind = "OPT" if cell["before_class"] == "OPT" else "REC"
            slot = escape(cell["slot"])
            heading = ""
            if j == 0:
                total = " → ".join(map(str, obs["active_by_status"]))
                heading = f'<th rowspan="3" scope="rowgroup">{name} · {NAMES[name]}<small>{total} TPC</small></th>'
            def pair(k):
                return " → ".join("—" if v is None else str(v) for v in (p[k], q[k]))
            rows.append(f"""<tr>{heading}<td>{slot}</td><td><b class="{kind}">{kind}</b></td>
              <td>{pair('OPT')}</td><td class="{status}">{pair('STATUS')}</td></tr>""")
            fields = "".join(f"<td>{pair(k)}</td>" for k in PLANES)
            raw.append(f"<tr><th>{name} · {slot}</th>{fields}</tr>")
    cols = "".join(f"<th>{k}</th>" for k in PLANES)
    return f"""<div class="scroll" role="region" tabindex="0" aria-label="Before and after">
    <table class="pairs"><thead><tr><th>Report</th><th>Position</th><th>Initial</th><th>OPT</th><th>STATUS</th>
    </tr></thead><tbody>{''.join(rows)}</tbody></table></div>
    <details><summary>Inspect all seven fields</summary>
    <p>Each cell lists the earlier and later bit. A dash means the value was unavailable.</p>
    <div class="scroll" role="region" tabindex="0" aria-label="All fields">
    <table class="raw"><thead><tr><th>Report · position</th>{cols}</tr></thead><tbody>{''.join(raw)}</tbody>
    </table></div></details>"""


def index(lay, paired):
    csv, decode = lay["public_csv"], lay["public_decode"]
    records = []
    for name in RECORD_IDS:
        v = lay["records"][name]
        if name.startswith("M"):
            a, b = v["per_gpc_lines"]
            origin = link(csv["per_gpc"]["url"] + f"#L{a}-L{b}", f"per_gpc.csv L{a}–{b}")
            n = v["per_die_line"]
            origin += " · " + link(csv["per_die"]["url"] + f"#L{n}", f"per_die.csv L{n}")
        elif name.startswith("N"):
            a, b = v["decode_lines"]
            origin = link(decode["text"]["url"] + f"#L{a}-L{b}", f"decode.txt L{a}–{b}")
            n = v["summary_line"]
            origin += " · " + link(decode["summary"]["url"] + f"#L{n}", f"summary.md L{n}")
        else:
            origin = escape(v["source"])
        order = " ".join(map(str, v["active_gpcs"]))
        records.append(f'<tr><th>{name}</th><td>{v["group_disable"]}</td><td>{order}</td><td>{origin}</td></tr>')
    refs = paired["sources"]
    return f"""<details><summary>Source index · all 12 records</summary>
    <p>H is a historical transcript, S a manually transcribed screenshot, and C a public pre-state.
    M records refer to binulahi CSV rows. N records refer to nvmmonkey decode excerpts.
    All data displayed here are embedded. External citations open only on request.</p>
    <div class="scroll" tabindex="0" role="region" aria-label="Source map">
    <table class="raw"><thead><tr><th>ID</th><th>Mask</th><th>Enabled GPCs</th><th>Origin</th></tr></thead>
    <tbody>{''.join(records)}</tbody></table></div>
    <p>Transition sources</p><ul>
    <li>T · {link(refs['T'], 'TU106 community excerpt, lines 22–36')}</li>
    <li>A · <code>{escape(refs['A'])}</code></li>
    <li>C · <code>{escape(refs['C'])}</code></li></ul></details>"""


def render():
    lay, paired = [json.loads((ROOT / "experiments" / f"{name}.json").read_bytes())
                   for name in ("layouts", "status-transitions")]
    validate(lay, paired)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AD102 · Topology evidence</title><style>{CSS}</style></head>
<body><main>
<header><div class="mast"><strong>AD102</strong> / TOPOLOGY STUDY <span>10DE · 2689</span></div>
<h1>Seven masks, one observed order</h1>
<p>Across six physical layouts, two OPT positions and one RECONF position line up at TPC0
in the first three enabled groups. Nine of the twelve records supply only partial evidence.</p></header>
<section>
<h2><em>01</em>Where the positions align</h2>
<p>Switch to active rank to remove disabled groups and number the rest from zero.
Rank describes this ordering only. It is not a hardware identifier.</p>
<fieldset><legend>Coordinate system</legend>
<input type="radio" id="physical" name="coordinates" checked>
<label for="physical">Physical GPC</label>
<input type="radio" id="rank" name="coordinates">
<label for="rank">Active rank</label>
{matrix(lay, False)}{matrix(lay, True)}
</fieldset>
<div class="key"><span><b class="OPT">OPT</b> Disable</span><span><b class="REC">REC</b> Reconfiguration</span>
<span><b class="off">×</b> Group disabled</span><span><b class="other">·</b> Other position</span></div>
<p class="callout"><strong>Read the outlines.</strong> Solid labels identify records H, S and C with seven fields.
Dashed labels identify positional proxies. M uses CSV disable and reconfiguration fields.
N uses decode excerpts without complete protection data. Neither establishes a STATUS readback.
Rows with only proxies use dashed colored cells.</p>
<p class="muted">H and N5 have different group masks but the same physical triple, GPC5, GPC6 and GPC7.
A overlaps S in layout and B overlaps H. Repeated readings of C count once. Records can overlap.</p>
</section>
<section><h2><em>02</em>What changed in the paired records</h2>
<p>In both Ada reports, STATUS changed at the RECONF position alone.
All four OPT positions stayed off. T is a Turing comparison from a different architecture.</p>
<p class="muted">STATUS 1 means off. A change to 0 means the position is reported active.
The totals use STATUS counts. The rows below use physical coordinates.</p>
{transition_tables(paired)}
<p class="callout"><strong>Limits of the comparison.</strong> T lacks RECONF and protection fields.
A lacks protection fields. Neither supplies a paired group mask.
C has two later readings of the same state, both reporting 68 SMs through CUDA attribute 16.
This is not a per-SM computation test.</p></section>
<section><h2><em>03</em>Evidence and scope</h2>
<p>These observations do not establish a universal placement rule, independent trials,
working silicon or successful OPT recovery on Ada.</p>
{index(lay, paired)}</section>
<footer>AD102 · OFFLINE REPORT <span>layouts.json &nbsp; / &nbsp; status-transitions.json</span></footer>
</main></body></html>
"""


CSS = """
:root{--ink:#142f3c;--green:#006154;--light:#d3e1df;--faint:#f1f5f3;--mono:Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;background:#edf1ed;color:var(--ink);font:16px/1.55 "Segoe UI",Arial,sans-serif}
main{max-width:1100px;margin:24px auto;background:#fffefa;box-shadow:0 12px 40px #172c3010}
header,section,footer{padding:32px 5%}
header{background:#122e38;color:white;border-top:5px solid #6bd6b6}
.mast,footer{font:13px/1.6 var(--mono);letter-spacing:1px;color:#aedfd0}
.mast span,footer span{float:right}
h1{font:normal clamp(35px,5vw,53px)/1.05 Georgia,serif;letter-spacing:-1px;margin:26px 0 12px}
header p{color:#daebe8;max-width:780px;margin:0}
section{border-bottom:1px solid var(--light)}h2{font-size:23px;line-height:1.25;margin:0 0 12px}
em{font:16px var(--mono);color:var(--green);padding-right:14px}
p{margin:8px 0 14px;max-width:88ch}
.muted,.view p,details p{font-size:14px;color:#465d66}
fieldset{border:0;padding:0;margin:20px 0 10px;min-width:0}
legend,input{width:1px;height:1px;position:absolute;clip-path:inset(50%);overflow:hidden}
label{display:inline-block;border:1px solid #94aaa7;padding:7px 18px;cursor:pointer;font-size:14px;
font-weight:600;border-radius:5px}input:checked+label{background:var(--green);border-color:var(--green);color:white}
label:hover{border-color:var(--green)}input:focus-visible+label,:focus-visible{outline:3px solid #429eda;outline-offset:2px}
#physical:checked~.ranked,#rank:checked~.physical{display:none}
.view p{margin:12px 0 5px}.scroll{overflow-x:auto}
table{width:100%;font:14px/1.4 var(--mono);text-align:center;border-collapse:collapse}
.map{border-collapse:separate;border-spacing:3px;table-layout:fixed;min-width:820px}
.ranked table{min-width:600px}
.map th:first-child{width:65px;text-align:left}.map thead th:last-child{width:178px;text-align:left;padding-left:8px}
.map td{height:40px;font-weight:600;border-radius:3px}
thead th{font:600 13px "Segoe UI",sans-serif;color:#4f626b;padding:8px 0}
.OPT{background:#ffe4a3;color:#634506}.REC{background:#cabff0;color:#41296c}
.other{background:#e1efe8;color:var(--green);font-size:18px}
.off{background:repeating-linear-gradient(135deg,#e7ebea,#e7ebea 2px,#f0f3f2 2px,#f0f3f2 6px);color:#52636b}
.partial .OPT,.partial .REC{outline:1px dashed currentColor;outline-offset:-3px}
.ids{text-align:left;padding-left:8px;white-space:nowrap}
.direct,.proxy{display:inline-block;padding:2px 4px;font:13px var(--mono);border-radius:3px}
.direct{background:var(--green);color:white;border:1px solid var(--green)}
.proxy{color:#435961;border:1px dashed #5c7174}
.map tbody tr:hover th{text-decoration:underline;text-underline-offset:4px}
small{display:block;font:12px/1.2 var(--mono)}
.key{display:flex;gap:10px 24px;flex-wrap:wrap;font-size:13px;margin:12px 0 20px}
.key b,.pairs b{padding:3px 6px;font:bold 13px var(--mono);border-radius:3px}
.callout{padding:14px 18px;border-left:3px solid var(--green);background:var(--faint);max-width:none;font-size:14px}
.pairs{min-width:550px}
.pairs td,.pairs th,.raw td,.raw th{border-bottom:1px solid #dce6e3;padding:9px 7px}
.pairs th:first-child,.raw th:first-child{text-align:left}
.pairs th[rowspan]{width:25%;font:600 15px "Segoe UI",Arial,sans-serif}
.pairs small{margin-top:5px;font-size:14px}
.pairs thead,.raw thead{background:var(--faint)}
.pairs tbody tr:nth-child(3n) td,.pairs th[rowspan]{border-bottom:2px solid #adc1bd}
.changed{background:#d7f1e3;color:#00573c;font-weight:bold}
details{border-block:1px solid var(--light);margin:18px 0;padding:12px 0}
summary{cursor:pointer;font-weight:600;color:var(--green)}
.raw{white-space:nowrap;font-size:13px}
a{color:var(--green);text-underline-offset:3px}code{overflow-wrap:anywhere}
footer{color:#4b6165;font-size:12px}
@media(max-width:700px){main{margin:0}section,header{padding:24px 5%}.mast,footer{letter-spacing:0;font-size:11px}
footer span{display:block;float:none}label{padding:6px 12px}.key{gap:10px 12px}
.map th:first-child{position:sticky;left:0;background:#fffefa}h2{font-size:20px}}
@media print{body{background:white;font-size:10pt;print-color-adjust:exact}main{box-shadow:none;margin:0}
header,section,footer{padding:10px 0}header{background:white;color:var(--ink)}header p,.mast{color:#344}label{display:none}
.scroll{overflow:visible}table.map,table.pairs,table.raw{min-width:0;font-size:10px}
table.map td{height:25px}table.map thead th:last-child{width:145px}table.map th:first-child{width:55px}
.proxy,.direct{font-size:10px}section,table{break-inside:avoid}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="compare the checked-in page without writing")
    args = parser.parse_args()
    page = render()
    check = HTMLParser()
    check.feed(page)
    check.close()
    require(page.count('<table class="map">') == 2 and page.count('scope="rowgroup"') == 3,
            "incomplete report")
    if args.check:
        require(OUTPUT.is_file() and OUTPUT.read_text(encoding="utf-8") == page,
                "research/evidence.html is absent or stale")
    else:
        OUTPUT.write_bytes(page.encode("utf-8"))
    print("Verified research/evidence.html" if args.check else "Generated research/evidence.html")


if __name__ == "__main__":
    main()
