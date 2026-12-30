"""Offline public evidence replay. Standard library, no hardware access."""
import json
from pathlib import Path
import subprocess
import sys
from topology import analyze

ROOT = Path(__file__).resolve().parents[1]


def main():
    for path, label in (("dumps/history/local-tpc.txt", "local-history"),
                        ("experiments/screenshot.txt", "screenshot")):
        observed = analyze((ROOT / path).read_bytes())
        saved = json.loads((ROOT / f"experiments/{label}.json").read_bytes())
        if observed != saved or not observed["consistent"]:
            raise ValueError("evidence mismatch in " + label)
        print(label, observed["blocks"][0]["active_tpc"], "active TPCs", flush=True)
    for name in ("validate_gr", "check_community", "check_sample_c", "compare_layouts", "paired_status",
                 "check_chain", "order_model", "summarize_repeats", "render_evidence",
                 "replay_green", "fit_logical_order", "render_pairs", "gr_order", "gr_followup", "gr_ids",
                 "gr_gh100", "tpc_rank_check", "pes_order", "scg_order", "ad103_order", "pair_shift",
                 "hopper_order", "pair_anchors", "cta_order", "bit_orders", "pes_coordinates",
                 "pes_inverse", "skyline", "tu104_pair"):
        flags = [] if name in {"check_sample_c","validate_gr"} else ["--check"]
        subprocess.run([sys.executable, "-B", "-X", "utf8", f"tools/{name}.py", *flags],
                       check=True, cwd=ROOT)
    subprocess.run([sys.executable,"-B","tools/replay_green.py","--check","--file",
                    "experiments/green-repeat.json"],check=True,cwd=ROOT)
    subprocess.run([sys.executable,"-B","tools/compare_green.py","experiments/green-map.json",
                    "experiments/green-repeat.json"],check=True,cwd=ROOT)
    subprocess.run([sys.executable,"-B","tools/replay_clocks.py"],check=True,cwd=ROOT)
    for name, flag in [('replay_affinity','--check'), ('replay_bound','--compare'), ('render_affinity','--check')]:
        subprocess.run([sys.executable,"-B","tools/"+name+".py",flag],check=True,cwd=ROOT)
    print("PASS  Standard-library replay complete. Use tools/replay_partition_math.py and tools/replay_matrix.py for NumPy checks.")


if __name__ == "__main__":
    main()
