#!/usr/bin/env python3

from __future__ import annotations
import argparse
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict

# fit_histos output (only file Combine should read)
SHAPES = ("/ceph/salshamaily/haa4K_FCCee/combine/ready_samples/RecoHiggs_mass_RecoKaonElecSel_rebinned.root")
DATA_FILE = SHAPES
DATA_HIST = "sum_bkg"
MERGED_DIR = "/ceph/salshamaily/haa4K_FCCee/merged_samples"
MERGED_CUT = "RecoKaonElecSel"
MERGED_VAR = "RecoHiggs_mass"
OUTDIR    = "/ceph/salshamaily/haa4K_FCCee/combine/datacards"
BIN_NAME  = "RecoHiggs_mass"
BKG       = "sum_bkg"
EE_PROC   = 0
MUMU_PROC = -1
BKG_PROC  = 1
SIGNAL_RE = re.compile(r"^mgp8_ee_(ee|mumu)H_HAlpAlp_(m[0-9p]+)_ecm240_(ctau[0-9]+m+)$")
POINT_RE  = re.compile(r"^mgp8_ee_llH_HAlpAlp_(m[0-9p]+)_ecm240_(ctau[0-9]+m+)$")

# Combine command options
COMBINE_MODES = {
    "expectsignal": ["-t", "-1", "--expectSignal=1"],
    "blind":        ["--run", "blind", "--rAbsAcc", "0.000001"],
}

# >>> "expectsignal" or "blind" <<<
COMBINE_MODE = "blind"

def axis(h):
    ax = h.GetXaxis()
    return h.GetNbinsX(), ax.GetXmin(), ax.GetXmax()

def print_axis(label, h):
    n, xmin, xmax = axis(h)
    print(f"  {label}: {n} bins, [{xmin:.1f}, {xmax:.1f}] GeV, "
          f"integral={h.Integral():.4g}")

def point_name(mass, ctau):
    return f"mgp8_ee_llH_HAlpAlp_{mass}_ecm240_{ctau}"

def list_signal_points(path):
    import ROOT
    ROOT.gROOT.SetBatch(True)

    tf = ROOT.TFile.Open(path)
    if not tf or tf.IsZombie():
        raise SystemExit(f"Cannot open fit_histos file: {path}")
    h_bkg = tf.Get(BKG)
    if not h_bkg:
        raise SystemExit(f"Missing '{BKG}' in {path}")
    print("fit_histos (Combine templates):")
    print_axis(BKG, h_bkg)
    fitted_axis = axis(h_bkg)

    h_data = tf.Get(DATA_HIST)
    if not h_data:
        raise SystemExit(f"Missing data_obs hist '{DATA_HIST}' in {path}")
    print_axis(f"data_obs={DATA_HIST}", h_data)
    if axis(h_data) != fitted_axis:
        raise SystemExit("data_obs and sum_bkg binning differ in the fitted file.")

    merged_bkg = os.path.join(MERGED_DIR, f"sum_bkg_{MERGED_CUT}_histo.root")
    if os.path.isfile(merged_bkg):
        mf = ROOT.TFile.Open(merged_bkg)
        h_m = mf.Get(MERGED_VAR) if mf and not mf.IsZombie() else None
        print("merge_histos (upstream of fit; not used in the card):")
        if h_m:
            print_axis(f"sum_bkg/{MERGED_VAR}", h_m)
            if axis(h_m) != fitted_axis:
                print("  (different axis is expected: fit_histos rebins to the SR)")
        mf.Close()
    else:
        print(f"merge_histos file not found (ok): {merged_bkg}")

    by_point = defaultdict(dict)
    skipped = []
    for k in tf.GetListOfKeys():
        name = k.GetName()
        match = SIGNAL_RE.match(name)
        if not match:
            continue
        flavour, mass, ctau = match.groups()
        h = tf.Get(name)
        integral = h.Integral() if h else 0.0
        if integral > 0.0:
            by_point[(mass, ctau)][flavour] = name
        else:
            skipped.append(name)
    tf.Close()

    if skipped:
        print(f"Skipping {len(skipped)} empty signal histogram(s):")
        for name in skipped:
            print(f"  {name}")

    points = []
    for (mass, ctau), flavours in sorted(by_point.items()):
        ee = flavours.get("ee")
        mumu = flavours.get("mumu")
        if not ee or not mumu:
            print(f"skip {point_name(mass, ctau)}: need both ee and mumu "
                  f"(have {sorted(flavours)})")
            continue
        points.append(dict(name=point_name(mass, ctau), ee=ee, mumu=mumu))

    if not points:
        raise SystemExit(f"No complete ee+mumu signal points in {path}")
    return points

def write_datacard(card_path, ee_signal, mumu_signal):
    card = f"""\
# text2workspace.py  datacard.txt  -o ws.root
# combine -M AsymptoticLimits ws.root -t -1 --expectSignal=1 > result.txt
# combine -M AsymptoticLimits ws.root --run blind --rAbsAcc 0.000001 > result.txt

imax	1 number of bins
jmax	* number of processes minus 1
kmax	* number of nuisance parameters
--------------------------------------------------------------------------------
shapes	data_obs	*	{DATA_FILE}	{DATA_HIST}
shapes	*		*	{SHAPES}	$PROCESS
--------------------------------------------------------------------------------
bin			{BIN_NAME}
observation		-1
--------------------------------------------------------------------------------
bin			{BIN_NAME}		{BIN_NAME}		{BIN_NAME}
process		{ee_signal}	{mumu_signal}	{BKG}
process		{EE_PROC}		{MUMU_PROC}		{BKG_PROC}
rate		-1		-1		-1
--------------------------------------------------------------------------------
scale rateParam * {BKG} 1.0 [0,20]

* autoMCStats 1 1
"""
    with open(card_path, "w") as f:
        f.write(card)

def existing_sample_dirs():
    if not os.path.isdir(OUTDIR):
        return []
    dirs = []
    for name in sorted(os.listdir(OUTDIR)):
        if not POINT_RE.match(name):
            continue
        sample_dir = os.path.join(OUTDIR, name)
        if os.path.isfile(os.path.join(sample_dir, "datacard.txt")):
            dirs.append(sample_dir)
    return dirs

def run_combine(sample_dir, mode=COMBINE_MODE):
    tw = shutil.which("text2workspace.py")
    comb = shutil.which("combine")
    if tw is None or comb is None:
        raise SystemExit(
            "text2workspace.py / combine not in PATH. "
            "Load the Combine environment, then run: python make_datacards.py --run"
        )

    tw_cmd = [tw, "datacard.txt", "-o", "ws.root"]
    comb_cmd = [comb, "-M", "AsymptoticLimits", "ws.root"] + COMBINE_MODES[mode]

    proc_tw = subprocess.run(
        tw_cmd,
        cwd=sample_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    sys.stdout.write(proc_tw.stdout)
    if proc_tw.returncode != 0:
        raise SystemExit(
            f"text2workspace.py failed in {sample_dir} "
            f"(exit {proc_tw.returncode})"
        )

    result_path = os.path.join(sample_dir, "result.txt")
    with open(result_path, "w") as result:
        proc_comb = subprocess.run(
            comb_cmd,
            cwd=sample_dir,
            stdout=result,
            stderr=subprocess.STDOUT,
            text=True,
        )
    with open(result_path) as result:
        sys.stdout.write(result.read())
    if proc_comb.returncode != 0:
        raise SystemExit(
            f"combine failed in {sample_dir} "
            f"(exit {proc_comb.returncode})"
        )

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run",
        action="store_true",
        help="Run text2workspace.py and combine in each sample dir",
    )
    args = parser.parse_args()

    if COMBINE_MODE not in COMBINE_MODES:
        raise SystemExit(
            f"Invalid COMBINE_MODE '{COMBINE_MODE}'. "
            f"Choose one of: {sorted(COMBINE_MODES)}"
        )

    if not args.run:
        if not os.path.isfile(SHAPES):
            raise SystemExit(f"Missing fit_histos file: {SHAPES}")
        points = list_signal_points(SHAPES)
        os.makedirs(OUTDIR, exist_ok=True)
        print(f"data_obs : {DATA_FILE}  ({DATA_HIST})")
        print(f"shapes   : {SHAPES}")
        print(f"outdir   : {OUTDIR}")
        print(f"cards    : {len(points)}")
        for point in points:
            sample_dir = os.path.join(OUTDIR, point["name"])
            os.makedirs(sample_dir, exist_ok=True)
            write_datacard(
                os.path.join(sample_dir, "datacard.txt"),
                point["ee"],
                point["mumu"],
            )
            print(f"  {sample_dir}/datacard.txt")
            print(f"    process {EE_PROC}: {point['ee']}")
            print(f"    process {MUMU_PROC}: {point['mumu']}")
            print(f"    process {BKG_PROC}: {BKG}")
        print("\nThen:")
        print(f"  python {os.path.basename(sys.argv[0])} --run")
        return

    sample_dirs = existing_sample_dirs()
    if not sample_dirs:
        raise SystemExit(
            f"No datacard.txt under {OUTDIR}.\n"
            "First run:  python make_datacards.py"
        )
    print(f"Running Combine in {len(sample_dirs)} directories (mode: {COMBINE_MODE})")
    for sample_dir in sample_dirs:
        print(f"=== {os.path.basename(sample_dir)} ===")
        run_combine(sample_dir, COMBINE_MODE)

if __name__ == "__main__":
    main()