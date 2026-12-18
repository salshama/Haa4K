#!/usr/bin/env python3
"""
Submits FCCAnalyses stage1, stage2, or final
python3 analysis_job.py stage1|stage2|final
"""

import glob
import os
import re
import subprocess
import sys
import time

METHOD        = "condor"    # "tmux" or "condor"
DRY_RUN       = False        # True: write scripts and does not launch
MAX_TMUX_JOBS = 8

CONDOR_WALLTIME_S = 86400
CONDOR_MEMORY_MB  = 10000   # same request as the existing FCCAnalyses jobs
ACCOUNTING_GROUP  = "cms.higgs"

base_dir        = "/ceph/salshamaily/haa4K_FCCee/"
mg_dir          = base_dir + "madgraph_3.7.1/"   # where the LHE files live
generation_dir  = base_dir + "generation/"       # cards get written here
delphes_dir     = base_dir + "delphes/"
condor_dir      = base_dir + "HTCondor/"         # condor files and logs
local_setup     = base_dir + "setup_local.sh"
delphes_tcl     = delphes_dir + "card_IDEA.tcl"
edm4hep_cfg     = delphes_dir + "edm4hep_output_config.tcl"

analysis_dir    = base_dir + "analysis/"
bkg_setup       = "/ceph/sgiappic/FCCAnalyses/setup.sh"

STAGES = {
    "stage1": "analysis_stage1.py",
    "stage2": "analysis_stage2.py",
    "final":  "analysis_final.py",
}

def analysis_path(stage: str) -> str:
    return analysis_dir + STAGES[stage]

def read_analysis(stage: str) -> str:
    path = analysis_path(stage)
    if not os.path.isfile(path):
        raise SystemExit(f"analysis file not found: {path}")
    with open(path) as fh:
        return fh.read()

def py_path(text: str, key: str, src: str) -> str:
    m = re.search(rf'^{key}\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        raise SystemExit(f"{key} not found in {src}")
    return m.group(1).rstrip("/")

def process_names(text: str, src: str) -> list:
    m       = re.search(r"processList\s*=\s*\{(.*?)\n\}", text, re.S)
    if not m:
        raise SystemExit(f"processList not found in {src}")
    names   = re.findall(r'"([^"]+)"\s*:\s*\{', m.group(1))
    if not names:
        raise SystemExit(f"processList is empty in {src}")
    return names

def root_files(input_dir: str, process: str) -> list:
    folder = os.path.join(input_dir, process)
    if os.path.isdir(folder):
        found = sorted(glob.glob(os.path.join(folder, "*.root")))
        if found:
            return found
    one = os.path.join(input_dir, process + ".root")
    if os.path.isfile(one):
        return [one]
    return []

def write_run_script(path: str, ananame: str, infile: str, rootout: str, setup: str) -> str:
    parent = os.path.dirname(rootout)
    s  = "#!/bin/bash\n"
    s += "set -o pipefail\n"
    s += f"source {setup}\n"
    s += f"cd {analysis_dir}\n"
    s += f'if [ ! -f "{infile}" ]; then\n'
    s += f'    echo "[ERROR] ROOT file not found: {infile}" >&2\n'
    s += "    exit 1\n"
    s += "fi\n"
    s += f'mkdir -p "{parent}"\n'
    s += (f'fccanalysis run {ananame} --batch --output "{rootout}" '
          f'--files-list "{infile}"\n')
    s += "rc=$?\n"
    s += 'echo "=== Done (exit code $rc) ==="\n'
    s += "exit $rc\n"
    with open(path, "w") as fh:
        fh.write(s)
    os.chmod(path, 0o755)
    return path

def write_final_script(path: str) -> str:
    s  = "#!/bin/bash\n"
    s += "set -o pipefail\n"
    s += f"source {bkg_setup}\n"
    s += f"cd {analysis_dir}\n"
    s += "fccanalysis final analysis_final.py\n"
    s += "rc=$?\n"
    s += 'echo "=== Done (exit code $rc) ==="\n'
    s += "exit $rc\n"
    with open(path, "w") as fh:
        fh.write(s)
    os.chmod(path, 0o755)
    return path

def write_condor_sub(job_dir: str, script: str) -> str:
    cfg  = "universe\t\t\t\t\t= vanilla\n"
    cfg += f"accounting_group\t\t\t= {ACCOUNTING_GROUP}\n"
    cfg += f"executable\t\t\t\t= {script}\n"
    cfg += f"log\t\t\t\t\t\t= {job_dir}condor.log\n"
    cfg += f"output\t\t\t\t\t= {job_dir}condor.out\n"
    cfg += f"error\t\t\t\t\t\t= {job_dir}condor.err\n"
    cfg += f'+RequestWalltime\t\t\t= "{CONDOR_WALLTIME_S}"\n'
    cfg += f"request_memory\t\t\t\t= {CONDOR_MEMORY_MB} MB\n"
    cfg += "request_cpus\t\t\t\t= 1\n"
    cfg += "requirements\t\t\t\t= (TARGET.ProvidesCPU && TARGET.ProvidesEKPResources)\n"
    cfg += "should_transfer_files\t\t= IF_NEEDED\n"
    cfg += "when_to_transfer_output\t\t= ON_EXIT\n"
    cfg += "queue 1\n"
    path = job_dir + "job_submit.cfg"
    with open(path, "w") as fh:
        fh.write(cfg)
    return path

def n_tmux_jobs() -> int:
    r = subprocess.run(["tmux", "ls"], capture_output=True, text=True)
    return sum(1 for line in r.stdout.splitlines() if line.startswith(("f1_", "f2_", "ff_")))

def launch_tmux(session: str, script: str) -> None:
    while n_tmux_jobs() >= MAX_TMUX_JOBS:
        time.sleep(60)
    subprocess.run(["tmux", "new-session", "-d", "-s", session, "bash", script])

def launch(job_dir: str, script: str, session: str) -> None:
    if METHOD == "tmux":
        launch_tmux(session, script)
    else:
        sub = write_condor_sub(job_dir, script)
        os.system(f"condor_submit {sub}")

def input_list(job_dir: str, files: list) -> str:
    if len(files) == 1:
        return files[0]
    path = job_dir + "files.list"
    with open(path, "w") as fh:
        fh.write("\n".join(files) + "\n")
    return path

def submit_stage(stage: str, text: str) -> None:
    src         = analysis_path(stage)
    ananame     = STAGES[stage]
    output_dir  = py_path(text, "outputDir", src)
    names       = process_names(text, src)
    if stage == "stage1":
        input_dir   = delphes_dir.rstrip("/")
        setup       = local_setup
        prefix      = "f1"
    else:
        input_dir   = py_path(text, "inputDir", src)
        setup       = bkg_setup
        prefix      = "f2"
    print(f"input:  {input_dir}")
    print(f"output: {output_dir}")
    print(f"setup:  {setup}")
    print(f"processes: {len(names)}")

    nlaunched = 0
    for process in names:
        files = root_files(input_dir, process)
        if not files:
            print(f"[WARN] no ROOT files for {process} under {input_dir}")
            continue

        job_dir = condor_dir + f"{stage}/" + process + "/"
        rootout = os.path.join(output_dir, process + ".root")
        session = f"{prefix}_{process}"
        os.makedirs(job_dir, exist_ok=True)
        infile  = input_list(job_dir, files)
        script  = write_run_script(job_dir + "run.sh", ananame, infile, rootout, setup)
        if METHOD == "condor":
            write_condor_sub(job_dir, script)

        if DRY_RUN:
            print(f"[{process}] DRY RUN ({METHOD}): {rootout}")
            continue

        launch(job_dir, script, session)
        nlaunched += 1
        print(f"[{process}] launched via {METHOD}")

    print(f"\nLaunched: {nlaunched}")

def submit_final(text: str) -> None:
    src         = analysis_path("final")
    output_dir  = py_path(text, "outputDir", src)
    job_dir     = condor_dir + "final/"
    session     = "ff_final"
    print(f"final output: {output_dir}")
    print(f"setup: {bkg_setup}")

    os.makedirs(job_dir, exist_ok=True)
    script = write_final_script(job_dir + "run.sh")
    if METHOD == "condor":
        write_condor_sub(job_dir, script)

    if DRY_RUN:
        print(f"[final] DRY RUN ({METHOD}): {script}")
        print("\nLaunched: 0")
        return

    launch(job_dir, script, session)
    print("[final] launched via {0}".format(METHOD))
    print("\nLaunched: 1")

def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in STAGES:
        raise SystemExit("usage: python3 analysis_job.py stage1|stage2|final")
    if METHOD not in ("tmux", "condor"):
        raise ValueError(f"METHOD must be 'tmux' or 'condor', got {METHOD!r}")

    stage   = sys.argv[1]
    text    = read_analysis(stage)
    print(f"Method: {METHOD} | dry run: {DRY_RUN} | stage: {stage}")
    if stage == "final":
        submit_final(text)
    else:
        submit_stage(stage, text)

if __name__ == "__main__":
    main()