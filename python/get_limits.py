#!/usr/bin/env python3

from __future__ import annotations
import os
import re
from collections import defaultdict
import numpy as np
import matplotlib.pyplot as plt
import ROOT

try:
    import mplhep as hep
    plt.style.use(hep.style.CMS)
except Exception:
    pass

plt.rcParams.update({"font.size": 20})
ROOT.gROOT.SetBatch(True)

DATACARD_DIR = "/ceph/salshamaily/haa4K_FCCee/combine/datacards"
OUT_DIR = "/ceph/salshamaily/haa4K_FCCee/analysis/plots_output/statistics"
COMBINE_FILE = "higgsCombineTest.AsymptoticLimits.mH120.root"

# analysis_final.py contains the inline `processList = {...}` dict with
# per-sample "crossSection" entries. XSEC_PB is parsed straight out of
# this file's source text instead of being hardcoded or re-typed.
ANALYSIS_FINAL_PY = "/ceph/salshamaily/haa4K_FCCee/analysis/analysis_final.py"

# None = most sensitive ctau at each mass. Or e.g. "1mm".
CTAU = None
LL_RE = re.compile(r"^mgp8_ee_llH_HAlpAlp_(m[0-9p]+)_ecm240_(ctau[0-9]+m+)$")
# Matches one processList entry for a per-flavor generation sample, e.g.:
#   "mgp8_ee_eeH_HAlpAlp_m0p05_ecm240_ctau1mm": {..., "crossSection": 9.55e-04, ...},
XSEC_LINE_RE = re.compile(
    r'"(mgp8_ee_(ee|mumu)H_HAlpAlp_(m[0-9p]+)_ecm240_ctau[0-9]+m+)"'
    r'\s*:\s*\{([^}]*)\}'
)
XSEC_VALUE_RE = re.compile(r'"crossSection"\s*:\s*([0-9.eE+\-]+)')
CTAU_ORDER = ["1mm", "10mm", "1m", "2m"]
Q_OBS, Q_EXP, Q_M1, Q_P1 = -1.0, 0.50, 0.16, 0.84
Q_M2, Q_P2 = 0.025, 0.975

INFO_PROC = r"$e^+e^- \rightarrow ZH,\ Z\rightarrow \ell^+\ell^-,\ H\rightarrow aa$"

# How to draw the red "theoretical prediction" curve:
#   "xsec_ref"    -> (current behavior) plot the same sigma*BR(Z->ll)
#                     reference values used to normalize the signal/limit,
#                     mass-dependent (tracks XSEC_LL).
#   "sm_br_limit" -> plot sigma_SM(ee->ZH, Z->ll) x a benchmark BR(H->BSM)
#                     cap (here: ATLAS Run 2 H->invisible limit), flat vs m_a.
THEORY_MODE = "sm_br_limit"

# ---- Only used when THEORY_MODE == "sm_br_limit" ----------------------------
# ORIGINAL values (kept for reference):
# SIGMA_SM_ZH_LL_PB = 9.5532e-04   # sigma_SM(ee->ZH)*BR(Z->ll) at 240 GeV
# BR_H_BSM_LIMIT = 0.10            # PDG-style benchmark cap on BR(H->BSM)

#   sigma(ee->ZH) at 240 GeV ~ 200 fb (FCC-ee, arXiv:2512.21290)
#   BR(Z->ee) + BR(Z->mumu) ~ 6.73% (PDG)
#   BR(H->inv) < 0.107 at 95% CL (ATLAS Run 2 combination, arXiv:2405.04914)
SIGMA_ZH_PB = 0.200
BR_Z_LL = 0.0673
SIGMA_SM_ZH_LL_PB = SIGMA_ZH_PB * BR_Z_LL   # sigma_SM(ee->ZH)*BR(Z->ll) [pb]
BR_H_BSM_LIMIT = 0.107

# Legend label for the red line.
# ORIGINAL: THEORY_LABEL = "Theoretical Prediction"
THEORY_LABEL = r"Theoretical benchmark"


def mass_from_tag(tag):
    return float(tag[1:].replace("p", "."))

def ctau_from_tag(tag):
    return tag.replace("ctau", "")

def load_xsec_pb(path=ANALYSIS_FINAL_PY):
    if not os.path.isfile(path):
        raise SystemExit(
            f"Missing analysis script: {path}\n"
            "Set ANALYSIS_FINAL_PY to the script containing processList."
        )
    with open(path) as f:
        src = f.read()

    xsec = {}
    for m in XSEC_LINE_RE.finditer(src):
        name, flavor_tag, mass_tag, body = m.groups()
        xs_match = XSEC_VALUE_RE.search(body)
        if not xs_match:
            print(f"WARNING: no crossSection found for {name}, skipping")
            continue

        flavor = "ee" if flavor_tag == "ee" else "mumu"
        mass = mass_from_tag(mass_tag)
        xs = float(xs_match.group(1))

        key = (flavor, mass)
        if key in xsec and abs(xsec[key] - xs) > 1e-9:
            print(
                f"WARNING: inconsistent xsec for {key}: "
                f"{xsec[key]:.6g} vs {xs:.6g} pb ({name})"
            )
        xsec[key] = xs

    if not xsec:
        raise SystemExit(f"No matching samples found in {path}")
    return xsec

XSEC_PB = load_xsec_pb()

XSEC_LL = {
    m: XSEC_PB[("ee", m)] + XSEC_PB[("mumu", m)]
    for (flav, m) in XSEC_PB if flav == "ee"}


def match_quantile(qmap, target, tol=2e-3):
    for q, val in qmap.items():
        if abs(q - target) < tol:
            return val
    return None

def read_quantiles(path):
    tf = ROOT.TFile.Open(path)
    if not tf or tf.IsZombie():
        return None
    tree = tf.Get("limit")
    if not tree:
        tf.Close()
        return None
    qmap = {}
    for i in range(tree.GetEntries()):
        tree.GetEntry(i)
        qmap[float(tree.quantileExpected)] = float(tree.limit)
    tf.Close()
    return qmap

def load_rows():
    rows = []
    if not os.path.isdir(DATACARD_DIR):
        raise SystemExit(f"Missing {DATACARD_DIR}")

    for name in sorted(os.listdir(DATACARD_DIR)):
        match = LL_RE.match(name)
        if not match:
            continue
        path = os.path.join(DATACARD_DIR, name, COMBINE_FILE)
        if not os.path.isfile(path):
            print(f"skip {name}: missing {COMBINE_FILE}")
            continue

        qmap = read_quantiles(path)
        if not qmap:
            print(f"skip {name}: empty or unreadable limit tree")
            continue

        obs = match_quantile(qmap, Q_OBS)
        exp = match_quantile(qmap, Q_EXP)
        m1 = match_quantile(qmap, Q_M1)
        p1 = match_quantile(qmap, Q_P1)
        m2 = match_quantile(qmap, Q_M2)
        p2 = match_quantile(qmap, Q_P2)
        
        if exp is None and obs is not None:
            exp = obs
        if m1 is None and exp is not None:
            m1 = exp
        if p1 is None and exp is not None:
            p1 = exp
        if exp is None or m1 is None or p1 is None:
            print(f"skip {name}: missing median or +/-1sigma")
            continue
        if m2 is None:
            m2 = m1
        if p2 is None:
            p2 = p1

        mass_tag, ctau_tag = match.groups()
        mass = mass_from_tag(mass_tag)
        ctau = ctau_from_tag(ctau_tag)
        xsec = XSEC_LL.get(mass)
        if xsec is None:
            print(f"skip {name}: no xsec for m_a={mass}")
            continue

        rows.append(
            dict(ctau=ctau, mass=mass, exp=exp, m1=m1, p1=p1, m2=m2, p2=p2, xsec=xsec))
    return rows

def pick_points(rows):
    by_mass = defaultdict(list)
    for r in rows:
        if CTAU is not None and r["ctau"] != CTAU:
            continue
        by_mass[r["mass"]].append(r)

    picked = []
    for mass in sorted(by_mass):
        cands = by_mass[mass]
        best = min(cands, key=lambda r: r["exp"] * r["xsec"])
        picked.append(best)
        if CTAU is None and len(cands) > 1:
            print(
                f"ll  m_a={mass:g} GeV  using ctau={best['ctau']}  "
                f"sigmaBR={best['exp'] * best['xsec']:.3e} pb"
            )
    return picked

def theory_curve():
    masses = sorted(XSEC_LL)
    if THEORY_MODE == "xsec_ref":
        return np.array(masses), np.array([XSEC_LL[m] for m in masses])
    elif THEORY_MODE == "sm_br_limit":
        vals = np.full(len(masses), SIGMA_SM_ZH_LL_PB * BR_H_BSM_LIMIT)
        return np.array(masses), vals
    else:
        raise ValueError(f"Unknown THEORY_MODE: {THEORY_MODE}")

def arrays_from_pts(pts):
    ma = np.array([p["mass"] for p in pts], dtype=float)
    exp = np.array([p["exp"] * p["xsec"] for p in pts], dtype=float)
    m1 = np.array([p["m1"] * p["xsec"] for p in pts], dtype=float)
    p1 = np.array([p["p1"] * p["xsec"] for p in pts], dtype=float)
    m2 = np.array([p["m2"] * p["xsec"] for p in pts], dtype=float)
    p2 = np.array([p["p2"] * p["xsec"] for p in pts], dtype=float)
    return ma, exp, m1, p1, m2, p2

def paint_brazil(ax, pts):
    ma, exp, m1, p1, m2, p2 = arrays_from_pts(pts)
    theo_m, theo_s = theory_curve()
    fill_2s = ax.fill_between(ma, m2, p2, color="gold", alpha=1.0, zorder=1)
    fill_1s = ax.fill_between(ma, m1, p1, color="limegreen", alpha=1.0, zorder=2)
    line_theo = ax.plot(theo_m, theo_s, color="red", linewidth=2, linestyle="-", zorder=3)
    line_exp = ax.plot(
        ma, exp, color="black", linestyle="--", marker="o",
        markersize=7, linewidth=2, zorder=4,
    )
    ax.set_xlim(ma.min(), ma.max())
    ax.set_ylim(0.0, float(np.max(p2)) * 1.25)
    ax.ticklabel_format(axis="y", style="sci", scilimits=(0, 0))
    return line_exp[0], line_theo[0], fill_1s, fill_2s

def draw_ll(rows):
    pts = pick_points(rows)
    if not pts:
        print("no points for ll")
        return

    fig, ax = plt.subplots()
    line_exp, line_theo, fill_1s, fill_2s = paint_brazil(ax, pts)

    ax.set_xlabel(r"$m_a$ [GeV]")
    ax.set_ylabel(
        r"$\sigma \times \mathrm{BR}(H\rightarrow aa\rightarrow K^+K^-K^+K^-)$ [pb]")
    ax.yaxis.get_offset_text().set_fontsize(20)
    ax.set_title(r"$\mathbf{FCC\!-\!ee\ Simulation\ (Delphes)}$", loc="left", fontsize=20)
    ax.set_title(r"$10.8\,\mathrm{ab}^{-1}$ (240 GeV)", loc="right", fontsize=19)

    info_lines = "\n".join([
        r"$\sqrt{s} = 240.0$ GeV",
        r"$\mathcal{L} = 10.8$ ab$^{-1}$",
        INFO_PROC,])
    
    ax.text(
        0.03, 0.95, info_lines, transform=ax.transAxes,
        fontsize=14, va="top", ha="left", linespacing=1.6,)
    
    ax.legend(
    	handles=[line_exp, fill_1s, fill_2s],
#         handles=[line_exp, line_theo, fill_1s, fill_2s],
        # ORIGINAL: labels=["Expected Limit", "Theoretical Prediction", "68% expected", "95% expected"],
#         labels=["Expected Limit", THEORY_LABEL, "68% expected", "95% expected"],
        labels=["Expected Limit", "68% expected", "95% expected"],
        loc="upper right", frameon=False, fontsize=13,)
    
    fig.subplots_adjust(left=0.18, right=0.97, bottom=0.15, top=0.88)
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "limit_ll")
    fig.savefig(out + ".pdf")
    print(f"Wrote {out}.pdf")
    plt.close(fig)

def draw_all_ctau(rows):
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    handles = None

    for ax, ctau in zip(axes.ravel(), CTAU_ORDER):
        pts = sorted([r for r in rows if r["ctau"] == ctau], key=lambda p: p["mass"])
        ax.set_title(rf"$c\tau_a={ctau}$", fontsize=16)
        if not pts:
            ax.text(0.5, 0.5, "no Combine output", ha="center", va="center",
                    transform=ax.transAxes)
            continue
        print(f"ll  ctau={ctau}: {len(pts)} mass points")
        handles = paint_brazil(ax, pts)
        ax.set_xlabel(r"$m_a$ [GeV]", fontsize=14)
        ax.set_ylabel(r"$\sigma\times\mathrm{BR}$ [pb]", fontsize=14)
        ax.yaxis.get_offset_text().set_fontsize(12)

    fig.suptitle(
        r"$\mathbf{FCCAnalyses:\ FCC\!-\!ee\ Simulation\ (Delphes)}$"
        "\n"
        + INFO_PROC
        + r", $\sqrt{s}=240~\mathrm{GeV}$, $\mathcal{L}=10.8~\mathrm{ab}^{-1}$",
        fontsize=16,
        y=0.98,
    )
    if handles is not None:
        fig.legend(
            handles=handles,
            # ORIGINAL: labels=["Expected Limit", "Theoretical Prediction", "68% expected", "95% expected"],
            labels=["Expected Limit", THEORY_LABEL, "68% expected", "95% expected"],
            loc="upper center", ncol=4, frameon=False, fontsize=12,
            bbox_to_anchor=(0.5, 0.91),
        )
    fig.subplots_adjust(left=0.10, right=0.98, bottom=0.08, top=0.82, wspace=0.28, hspace=0.35)
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "limitsall_ll")
    fig.savefig(out + ".pdf")
    print(f"Wrote {out}.pdf")
    plt.close(fig)

def ctau_sort_key(ctau):
    try:
        return CTAU_ORDER.index(ctau)
    except ValueError:
        return len(CTAU_ORDER)

def print_table(rows):
    print("\nctau    m_a [GeV]   mu_exp    sigmaBR_exp [pb]")
    print("-" * 52)
    for r in sorted(rows, key=lambda x: (ctau_sort_key(x["ctau"]), x["mass"])):
        print(
            f"{r['ctau']:6s}  {r['mass']:9.2f}  "
            f"{r['exp']:8.3g}  {r['exp'] * r['xsec']:8.3g}")

def summarize_by_mass(rows):
    """For each mass, rank all available ctau points by expected
    sigma*BR and tag the best (lowest/most sensitive expected limit)
    and worst (highest/least sensitive expected limit) among them.
    Returns a list of dicts, one row per (mass, ctau) point, in the
    same order the table/CSV are written."""
    by_mass = defaultdict(list)
    for r in rows:
        by_mass[r["mass"]].append(r)

    out_rows = []
    for mass in sorted(by_mass):
        cands = sorted(by_mass[mass], key=lambda r: ctau_sort_key(r["ctau"]))
        scored = [(r, r["exp"] * r["xsec"]) for r in cands]
        best_r, best_sbr = min(scored, key=lambda x: x[1])
        worst_r, worst_sbr = max(scored, key=lambda x: x[1])

        for r, sbr in scored:
            if r is best_r:
                category = "best (lowest limit)"
            elif r is worst_r and len(scored) > 1:
                category = "worst (highest limit)"
            else:
                category = ""
            out_rows.append(
                dict(
                    mass=mass,
                    ctau=r["ctau"],
                    mu_exp=r["exp"],
                    sigmaBR_exp=sbr,
                    category=category,
                )
            )
    return out_rows

def global_best_worst(rows):
    """Across the ENTIRE scan (every mass and every ctau together), find
    the single point with the lowest expected sigma*BR (globally most
    sensitive limit) and the single point with the highest (globally
    least sensitive limit)."""
    if not rows:
        return None, None
    scored = [(r, r["exp"] * r["xsec"]) for r in rows]
    best_r, best_sbr = min(scored, key=lambda x: x[1])
    worst_r, worst_sbr = max(scored, key=lambda x: x[1])
    best = dict(mass=best_r["mass"], ctau=best_r["ctau"], mu_exp=best_r["exp"], sigmaBR_exp=best_sbr)
    worst = dict(mass=worst_r["mass"], ctau=worst_r["ctau"], mu_exp=worst_r["exp"], sigmaBR_exp=worst_sbr)
    return best, worst

def save_summary_table(rows, out_dir=OUT_DIR):
    """Write expected-limit summaries across all ctau values:
      - a per-mass table flagging the best/worst ctau at each mass
      - a global best/worst point across the entire mass+ctau scan
    as both a human-readable .txt and a .csv."""
    summary = summarize_by_mass(rows)
    if not summary:
        print("No rows to summarize")
        return
    best_g, worst_g = global_best_worst(rows)

    os.makedirs(out_dir, exist_ok=True)

    txt_path = os.path.join(out_dir, "limits_summary.txt")
    header = f"{'m_a [GeV]':>10}  {'ctau':>6}  {'mu_exp':>10}  {'sigmaBR_exp [pb]':>18}  {'category':<22}"
    lines = ["=== Global best/worst across the full mass+ctau scan ===", ""]
    lines.append(
        f"Global best  (lowest expected limit):  m_a={best_g['mass']:.2f} GeV, "
        f"ctau={best_g['ctau']}, mu_exp={best_g['mu_exp']:.4g}, "
        f"sigmaBR_exp={best_g['sigmaBR_exp']:.4e} pb"
    )
    lines.append(
        f"Global worst (highest expected limit): m_a={worst_g['mass']:.2f} GeV, "
        f"ctau={worst_g['ctau']}, mu_exp={worst_g['mu_exp']:.4g}, "
        f"sigmaBR_exp={worst_g['sigmaBR_exp']:.4e} pb"
    )
    lines += ["", "=== Per-mass breakdown across ctau ===", "", header, "-" * len(header)]
    last_mass = None
    for r in summary:
        if last_mass is not None and r["mass"] != last_mass:
            lines.append("")
        lines.append(
            f"{r['mass']:10.2f}  {r['ctau']:>6}  {r['mu_exp']:10.4g}  "
            f"{r['sigmaBR_exp']:18.4e}  {r['category']:<22}"
        )
        last_mass = r["mass"]
    with open(txt_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"Wrote {txt_path}")

    csv_path = os.path.join(out_dir, "limits_summary.csv")
    with open(csv_path, "w") as f:
        f.write("mass_GeV,ctau,mu_exp,sigmaBR_exp_pb,category\n")
        f.write(
            f"{best_g['mass']:g},{best_g['ctau']},{best_g['mu_exp']:.6g},"
            f"{best_g['sigmaBR_exp']:.6e},GLOBAL BEST (lowest limit)\n"
        )
        f.write(
            f"{worst_g['mass']:g},{worst_g['ctau']},{worst_g['mu_exp']:.6g},"
            f"{worst_g['sigmaBR_exp']:.6e},GLOBAL WORST (highest limit)\n"
        )
        for r in summary:
            f.write(
                f"{r['mass']:g},{r['ctau']},{r['mu_exp']:.6g},"
                f"{r['sigmaBR_exp']:.6e},{r['category']}\n"
            )
    print(f"Wrote {csv_path}")

if __name__ == "__main__":
    rows = load_rows()
    print(f"Loaded {len(rows)} limit points")
    if not rows:
        raise SystemExit("No usable Combine outputs")
    print_table(rows)
    save_summary_table(rows)
    draw_ll(rows)
    draw_all_ctau(rows)