#!/usr/bin/env python3

import os
import glob
import csv
import ROOT
from analysis_stage1 import processList
import math

N_GENERATED = 500000

# use after stage1 and not  final to avoid final stage selection
STAGE_DIRS = {
    "selk":	"/ceph/salshamaily/haa4K_FCCee/analysis/filter1",
    "pt":	"/ceph/salshamaily/haa4K_FCCee/analysis/filter12",
    "all":	"/ceph/salshamaily/haa4K_FCCee/sig_samples",
}

TREE_NAME = "events"

PROCESS_LIST = list(processList.keys())
# PROCESS_LIST = [
    # "mgp8_ee_eeH_HAlpAlp_m0p05_ecm240_ctau1mm",
    # ... add every process key here, or import as shown above
# ]

OUTPUT_CSV = "cutflow_counts.csv"

def find_files(base_dir, proc):
    """Handle both 'proc.root' (single file) and 'proc/*.root' (chunked) layouts."""
    single = os.path.join(base_dir, f"{proc}.root")
    if os.path.isfile(single):
        return [single]
    chunked = sorted(glob.glob(os.path.join(base_dir, proc, "*.root")))
    return chunked

def count_tree_entries(files):
    """Sum TTree entries across all files for a process."""
    if not files:
        return None
    n = 0
    for f in files:
        tf = ROOT.TFile.Open(f)
        if not tf or tf.IsZombie():
            print(f"[WARN] could not open {f}")
            continue
        tree = tf.Get(TREE_NAME)
        if tree:
            n += tree.GetEntries()
        else:
            print(f"[WARN] no tree '{TREE_NAME}' found in {f}")
        tf.Close()
    return n

def get_n_generated(proc):
    if isinstance(N_GENERATED, dict):
        return N_GENERATED.get(proc)
    return N_GENERATED


def pdg_round(val, err):
    """Round err to 2 sig. figs (1 if its leading digits are 355-949), val to the same decimal place."""
    e = math.floor(math.log10(err))
    lead3 = round(err / 10 ** (e - 2))
    if lead3 <= 354:
        digits = 2
    elif lead3 <= 949:
        digits = 1
    else:
        e += 1
        digits = 2
    p = e - digits + 1  # power of ten of the last kept digit
    err_r = round(err / 10 ** p) * 10 ** p
    val_r = round(val / 10 ** p) * 10 ** p
    return val_r, err_r, p


def latex_yield(val, err):
    """LaTeX string for val +- err. Powers of ten 0 and 1 are typed out, others use a shared exponent."""
    if err == 0:
        return "\\(0\\)" if val == 0 else f"\\({val:g}\\)"
    val_r, err_r, p = pdg_round(val, err)
    exp10 = math.floor(math.log10(abs(val_r))) if val_r else 0
    if exp10 in (0, 1):
        dec = max(0, -p)
        return f"\\({val_r:.{dec}f} \\pm {err_r:.{dec}f}\\)"
    dec = max(0, exp10 - p)
    s = 10 ** exp10
    return f"\\(({val_r / s:.{dec}f} \\pm {err_r / s:.{dec}f})\\times10^{{{exp10}}}\\)"

def main():
    if not STAGE_DIRS:
        print("STAGE_DIRS is empty -- add at least one stage name -> directory.")
        return

    rows = []
    for proc in PROCESS_LIST:
        n_gen = get_n_generated(proc)
        row = {"process": proc, "n_generated": n_gen}
        summary_bits = []

        for stage_name, stage_dir in STAGE_DIRS.items():
            files = find_files(stage_dir, proc)
            if not files:
                print(f"[WARN] no files found for '{proc}' in {stage_dir}")
            n_events = count_tree_entries(files)

            row[f"{stage_name}_n_events"] = n_events
            if n_events is not None and n_gen:
                eff = n_events / n_gen
                row[f"{stage_name}_efficiency"] = eff
                summary_bits.append(f"{stage_name}={n_events} (eff={eff:.4f})")
            else:
                row[f"{stage_name}_efficiency"] = None
                summary_bits.append(f"{stage_name}=MISSING")

        rows.append(row)
        print(f"{proc}: n_generated={n_gen}  " + "  ".join(summary_bits))

    if rows:
        with open(OUTPUT_CSV, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
        print(f"\nWrote {len(rows)} rows to {OUTPUT_CSV}")
    else:
        print("No rows collected -- check STAGE_DIRS / PROCESS_LIST")

if __name__ == "__main__":
    main()