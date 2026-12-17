# H → aa → K⁺K⁻K⁺K⁻ at FCC-ee

Projected search for a rare Higgs decay at the Future Circular Collider electron–positron stage (FCC-ee). The signal is Higgsstrahlung at √s = 240 GeV, e⁺e⁻ → ZH, with Z → ℓ⁺ℓ⁻ (ℓ = e, μ) and H → aa → K⁺K⁻K⁺K⁻, where a is an axion-like particle.

The detector response is the IDEA concept in Delphes. The analysis uses an integrated luminosity of 10.8 ab⁻¹ and sets expected upper limits on σ × BR(H → aa → K⁺K⁻K⁺K⁻) with the CMS Combine tool.

Signal samples are generated privately. Standard Model backgrounds are taken from the FCC-ee Winter 2023 campaign. The ALP masses used for the limits are 1, 1.5, 5, 10, 20, 30, 40, 50 and 60 GeV, each at proper lifetimes cτ = 1 mm, 10 mm, 1 m and 2 m, with 500 000 events per point. The scripts also list m_a = 0.05, 0.1 and 0.5 GeV. These are included for completeness only and do not enter the limit setting: they lie below the a → K⁺K⁻ threshold (2m_K ≈ 0.987 GeV), so the four-kaon final state is kinematically forbidden.

This repository contains the analysis code for the master’s thesis *Searches for Rare Higgs Boson Decay at the FCC-ee* (KIT, ETP-KA/2026-18). Event files, MadGraph cards and Combine workspaces are not stored here.

Paths inside the scripts point at the working directory on the KIT storage system.

## Chain

1. MadGraph generates e⁺e⁻ → ZH, Z → ℓ⁺ℓ⁻, H → aa, and writes an LHE file. Pythia showers the event and decays each ALP to K⁺K⁻. Delphes applies the IDEA card and writes EDM4hep.
2. FCCAnalyses builds flat ntuples for signal and background, with the lepton pair, four charged kaons and the ALP vertices.
3. A second FCCAnalyses step books the histograms used in the selection and normalises them to 10.8 ab⁻¹.
4. Background histograms are summed, the recoil mass distribution is fitted, and Combine datacards are written for each mass and lifetime.
5. `combine -M AsymptoticLimits` produces the expected limit, which is then drawn against the ALP mass.

## Scripts

### Generation

The signal LHE files are produced beforehand with MadGraph. The simulation script below starts from those files. The MadGraph directory is not listed here; it holds the MadGraph5_aMC@NLO files used to generate the signal events.

| File | What it does |
| --- | --- |
| `setup_local.sh` | Sources the Key4hep release and prepends the local k4SimDelphes install so `DelphesPythia8_EDM4HEP` is on `PATH`. |
| `delphes/card_IDEA.tcl` | Delphes card for the IDEA detector concept. |
| `delphes/edm4hep_output_config.tcl` | Tells Delphes which generator and reconstructed collections to write into the EDM4hep output. |
| `python/event_simulation_norwgt.py` | For each existing LHE file, writes a Pythia card at the requested cτ and starts Pythia plus Delphes in a tmux or HTCondor session. |

### Reconstruction and plots

| File | What it does |
| --- | --- |
| `analysis/analysis_stage1.py` | FCCAnalyses configuration for the private signal samples. Reconstructs the lepton pair from Z, selects four charged kaons, and stores generator-level and reconstructed ALP vertices. |
| `analysis/analysis_stage2.py` | The same selection applied to the Winter 2023 Standard Model backgrounds. |
| `analysis/functions.h` | C++ helpers used by the FCCAnalyses data frames: Z candidate from a lepton pair, cone isolation, and missing energy. |
| `analysis/analysis_final.py` | Books the histograms, including the Higgs recoil mass, and scales them to 10.8 ab⁻¹. |
| `analysis/analysis_plots.py` | Drawing configuration for the stacked signal and background histograms. |
| `python/count_events.py` | Counts generated and selected events at each stage and writes `cutflow_counts.csv`. |
| `python/get_xsec.py` | Reads the MadGraph banner for each signal point and writes `use_xsec.py` with the cross sections used for normalisation. |

### Limits

| File | What it does |
| --- | --- |
| `python/merge_histos.py` | Adds the background histograms into one `sum_bkg` file and copies each signal histogram through. |
| `python/fit_histos.py` | Fits the summed recoil-mass background, compares several fit functions, and writes the rebinned signal and background histograms that Combine reads. |
| `python/make_datacards.py` | Builds one Combine datacard per mass and lifetime. The electron and muon channels are separate signal processes on top of the summed background. |
| `python/get_limits.py` | Reads the Combine asymptotic-limit files and plots σ × B against the ALP mass. |
| `python/plot_parameter_space.py` | Geometric estimate of how many ALPs decay inside a 2 m detector volume, using the generated cross section and cτ. This is not the reconstructed limit. |

`python/old/` holds earlier versions of the generation, rebinning and limit-plotting scripts, including a MadGraph reweighting workflow. The scripts in the tables above are the ones that match the current analysis.

## Requirements

The scripts expect a machine with access to the sample storage and to CVMFS. `setup_local.sh` loads Key4hep `2024-10-03`. Generation also needs MadGraph5_aMC@NLO 3.7.1, Pythia 8 and Delphes through k4SimDelphes. The ntuple and histogram steps run inside FCCAnalyses. The limit step needs ROOT and Combine.
Source the environment before running the simulation script:

```bash
source /ceph/salshamaily/haa4K_FCCee/setup_local.sh
```