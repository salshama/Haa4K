#!/usr/bin/env python3
"""
Reruns Pythia -> Delphes on already-generated MadGraph LHE files.
METHOD = "tmux"   -> each job runs in its own tmux session on this machine
METHOD = "condor" -> each job is submitted to HTCondor
"""

import os
import subprocess
import time
import itertools

METHOD        = "condor"     # "tmux" or "condor"
DRY_RUN       = False        # True: write cards/scripts but do not launch anything
MAX_TMUX_JOBS = 8            # tmux only: max sessions on this node

# condor settings
CONDOR_WALLTIME_S = 86400    # 24 h
CONDOR_MEMORY_MB  = 4000     # check condor.log of a test job and adjust
ACCOUNTING_GROUP  = "cms.higgs"

base_dir        = "/ceph/salshamaily/haa4K_FCCee/"
mg_dir          = base_dir + "madgraph_3.7.1/"   # where the LHE files live
generation_dir  = base_dir + "generation/"       # cards get written here
delphes_dir     = base_dir + "delphes/"
condor_dir      = base_dir + "HTCondor/"         # condor files and logs
local_setup     = base_dir + "setup_local.sh"
delphes_tcl     = delphes_dir + "card_IDEA.tcl"
edm4hep_cfg     = delphes_dir + "edm4hep_output_config.tcl"

nevents = 500000

channels = ["ee", "mumu"]
masses   = [0.05, 0.1, 0.5, 1.0, 1.5, 5.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
cah      = 1
ctaus_mm = [1.0, 10.0, 1000.0, 2000.0] # in mm

samples	= [(ch, ma, cah, ct) for ch, ma, ct in itertools.product(channels, masses, ctaus_mm)]

def format_ctau(ctau_mm: float) -> str:
    if ctau_mm >= 1000.0 and (ctau_mm % 1000.0 == 0):
        return f"{int(ctau_mm // 1000)}m"
    if ctau_mm == int(ctau_mm):
        return f"{int(ctau_mm)}mm"
    return f"{ctau_mm}".replace(".", "p") + "mm"

def format_cah(c: float) -> str:
    s = f"{c:.0e}"
    s = s.replace("e-0", "em").replace("e-", "em")
    s = s.replace("e+0", "e").replace("e+", "e")
    return s

def mg_tag(channel: str, ma: float, c: float) -> str:
    m = f"{ma}".replace(".", "p")
    if c == 1.0:
        return f"mgp8_ee_{channel}H_HAlpAlp_m{m}_ecm240"
    return f"mgp8_ee_{channel}H_HAlpAlp_m{m}_cah{format_cah(c)}_ecm240"

def point_tag(channel: str, ma: float, c: float, ctau_mm: float) -> str:
    return f"{mg_tag(channel, ma, c)}_ctau{format_ctau(ctau_mm)}"

def write_pythia_card(ma: float, ctau_mm: float, gen_dir: str, lhe_path: str) -> str:
    content  = 'Random:setSeed = on\n'
    content += 'Main:timesAllowErrors = 10\n'
    content += f'Main:numberOfEvents = {nevents}\n'
    content += '\n'
    content += 'Next:numberCount = 10000\n'
    content += '\n'
    content += 'Beams:frameType = 4\n'
    content += f'Beams:LHEF = {lhe_path}\n'
    content += '\n'
    content += 'Beams:allowMomentumSpread  = off\n'
    content += '\n'
    content += 'Beams:allowVertexSpread = on\n'
    content += 'Beams:sigmaVertexX = 5.96E-3\n'
    content += 'Beams:sigmaVertexY = 23.8E-6\n'
    content += 'Beams:sigmaVertexZ = 0.397\n'
    content += 'Beams:sigmaTime = 10.89    !  36.3 ps\n'
    content += '\n'
    content += 'PartonLevel:ISR = on\n'
    content += 'PartonLevel:FSR = on\n'
    content += '\n'
    content += '! decay of ALP\n'
    content += f'9000005:all = ALP void 0 0 0 {ma} 0 0 0 {ctau_mm:.6g}\n'
    content += '9000005:oneChannel = 1 1.000 0 321 -321\n'
    content += '9000005:mayDecay = on\n'
    content += '9000005:isResonance = off\n'
    content += '9000005:onMode = off      ! turn off all channels first\n'
    content += '9000005:onIfAny = 321     ! then re-enable channels with K+\n'
    content += '\n'
    content += '! decay of KAON\n'
    content += '321:mayDecay = off\n'
    content += '\n'
    content += 'LesHouches:setLifetime = 2'

    m    = f"{ma}".replace(".", "p")
    path = gen_dir + f"pythia_mg_m{m}_ctau{format_ctau(ctau_mm)}.cmd"
    with open(path, "w") as fh:
        fh.write(content)
    return path

def write_job_script(path: str, pythia_card: str, lhe_path: str, out_dir: str) -> str:
    s  = '#!/bin/bash\n'
    s += 'set -o pipefail\n'
    s += f'source {local_setup}\n'
    s += f'cd {base_dir}\n'
    s += f'if [ ! -f "{lhe_path}" ]; then\n'
    s += f'    echo "[ERROR] LHE file not found: {lhe_path}" >&2\n'
    s += '    exit 1\n'
    s += 'fi\n'
    s += f'rm -f {out_dir}DONE {out_dir}events.root\n'
    s += (f'DelphesPythia8_EDM4HEP {delphes_tcl} {edm4hep_cfg} "{pythia_card}" '
          f'{out_dir}events.root > {out_dir}run.log 2>&1\n')
    s += 'rc=$?\n'
    s += f'if [ $rc -eq 0 ]; then touch {out_dir}DONE; fi\n'
    s += 'echo "=== Done (exit code $rc) ==="\n'
    s += 'exit $rc\n'
    with open(path, "w") as fh:
        fh.write(s)
    os.chmod(path, 0o755)
    return path

def write_condor_sub(job_dir: str, script: str) -> str:
    cfg  = 'universe					= vanilla\n'
    cfg += f'accounting_group			= {ACCOUNTING_GROUP}\n'
    cfg += f'executable      			= {script}\n'
    cfg += f'log             			= {job_dir}condor.log\n'
    cfg += f'output          			= {job_dir}condor.out\n'
    cfg += f'error           			= {job_dir}condor.err\n'
    cfg += f'+RequestWalltime			= "{CONDOR_WALLTIME_S}"\n'
    cfg += f'request_memory  			= {CONDOR_MEMORY_MB} MB\n'
    cfg += 'request_cpus           		= 1\n'
    cfg += 'requirements           		= (TARGET.ProvidesCPU && TARGET.ProvidesEKPResources)\n'
    cfg += 'should_transfer_files  		= IF_NEEDED\n'
    cfg += 'when_to_transfer_output		= ON_EXIT\n'
    cfg += 'queue 1\n'
    path = job_dir + "job_submit.cfg"
    with open(path, "w") as fh:
        fh.write(cfg)
    return path

def n_tmux_jobs() -> int:
    r = subprocess.run(["tmux", "ls"], capture_output=True, text=True)
    return sum(1 for l in r.stdout.splitlines() if l.startswith("mgp8_"))

def tmux_session_exists(name: str) -> bool:
    return subprocess.run(["tmux", "has-session", "-t", name],
                          capture_output=True).returncode == 0

def launch_tmux(session: str, script: str) -> None:
    while n_tmux_jobs() >= MAX_TMUX_JOBS:
        time.sleep(60)
    subprocess.run(["tmux", "new-session", "-d", "-s", session, "bash", script])

def launch_condor(job_dir: str, script: str) -> None:
    sub = write_condor_sub(job_dir, script)
    os.system(f"condor_submit {sub}")

def ensure_lhe(lhe_path: str) -> bool:
    """Decompress once here so parallel jobs never gunzip the same file"""
    if os.path.isfile(lhe_path):
        return True
    if os.path.isfile(lhe_path + ".gz"):
        print(f"  Decompressing {lhe_path}.gz")
        subprocess.run(["gunzip", "-k", lhe_path + ".gz"])
    return os.path.isfile(lhe_path)

def main() -> None:
    if METHOD not in ("tmux", "condor"):
        raise ValueError(f"METHOD must be 'tmux' or 'condor', got {METHOD!r}")
    print(f"Method: {METHOD} | dry run: {DRY_RUN} | points: {len(samples)}")

    nlaunched = nskipped = 0
    for channel, ma, c, ctau_mm in samples:
        mgtag   = mg_tag(channel, ma, c)
        tag     = point_tag(channel, ma, c, ctau_mm)

        gen_dir     = generation_dir + mgtag + "/"
        lhe_path    = mg_dir + mgtag + "/Events/run_01/unweighted_events.lhe"
        out_dir     = delphes_dir + tag + "/"
        job_dir     = condor_dir + tag + "/"

        if os.path.isfile(out_dir + "DONE"):
            print(f"[{tag}] already done, skipping")
            nskipped += 1
            continue
        if METHOD == "tmux" and tmux_session_exists(tag):
            print(f"[{tag}] tmux session already running, skipping")
            nskipped += 1
            continue

        os.makedirs(gen_dir, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        os.makedirs(job_dir, exist_ok=True)

        if not ensure_lhe(lhe_path):
            print(f"[WARN] No LHE file for {mgtag} at {lhe_path}(.gz), skipping")
            nskipped += 1
            continue

        pythia_card = write_pythia_card(ma, ctau_mm, gen_dir, lhe_path)
        script      = write_job_script(job_dir + "run.sh", pythia_card, lhe_path, out_dir)

        if DRY_RUN:
            print(f"[{tag}] DRY RUN ({METHOD}): {script}")
            continue

        if METHOD == "tmux":
            launch_tmux(tag, script)
        else:
            launch_condor(job_dir, script)
        nlaunched += 1
        print(f"[{tag}] launched via {METHOD} (ctau={ctau_mm} mm)")

    print(f"\nLaunched: {nlaunched} | Skipped: {nskipped}")

if __name__ == "__main__":
    main()