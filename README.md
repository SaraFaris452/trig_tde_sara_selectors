# SDSS-VI TDE selectors · v0.7.0

One run finds unclassified nuclear transients, requests ATLAS forced photometry
for up to 20 candidates in total, then exports up to 50 targets per selector.
The four lists can overlap.

| Configuration | Ranking |
|---|---|
| [Physical](profiles/physical/config.yaml) | 0.55 × color score + 0.45 × current rise score, plus shared adjustments |
| [ATAT](profiles/atat/config.yaml) | Physical + 0.10 × ATAT P(TDE) |
| [BHRF](profiles/bhrf/config.yaml) | Physical + 0.10 × BHRF P(TDE) |
| [Rise](profiles/rise/config.yaml) | Physical + up to 0.30 for significant brightening in one filter on ≥3 nights with ≥4 detections |

`selector.py` retrieves data, applies cuts and writes SDSS outputs.
`selector_suite.py` measures trends and ranks the common pool.
`config.yaml` sets shared inputs and cuts. Each profile has its own weights
and a 0.10 WISE penalty. The run saves all settings in `config_used.yaml`.

## Selection

- Require a TNS report, activity within 20 days, Sherlock NT or SN context, offset <1″ and provisional declination ≥−25°.
- Remove classified contaminants and confirmed TDEs. Check DESI and SDSS spectroscopy. Reject by ML only if fresh, complete ATAT and BHRF probabilities for the same counterpart both exceed 0.70 for AGN or both exceed 0.60 for stellar sources.
- Require ≥2 detections at ≥5σ on ≥2 MJD days in 20 days, latest magnitude ≤21. Exclude confidently red or excessively fast-rising sources. Favor lower same-night, same-survey colors and recent brightening. ATLAS c−o affects rank only. Missing color is neutral. Peak and fading objects remain eligible.
- Reduce the score once for WISE AGN evidence from [DESI DR1](https://data.desi.lbl.gov/doc/releases/dr1/vac/agngal/) (`WISE_ANY_AGN`, bit 15 within 1″) or an optional WISE R90 list within 2″. DESI alone has limited coverage. Spectroscopic vetoes remain independent.
- Reuse recent or pending ATLAS requests. Recompute the scores with returned data. Flag Gaia DR3 astrometry and PS1 Stack/PSC morphology on the union of the four shortlists.

## One Utah test

First checkout only

```bash
git clone https://github.com/SaraFaris452/trig_tde_sara_selectors.git ~/TDE_selector_suite
```

For an existing checkout, run `cd ~/TDE_selector_suite` and `git status`.
On a clean main branch, run `git pull --ff-only`. Then use the existing Utah setup.

```bash
cd ~/TDE_selector_suite
export DUE_ROOT="${DUE_ROOT:-/uufs/chpc.utah.edu/common/home/sdss10/sdss6work/due}"
source "$DUE_ROOT/selectors/u6080952/trig_tde_sara/.venv/bin/activate"
export PYTHONPATH="$PWD/.deps${PYTHONPATH:+:$PYTHONPATH}"
export PGPASSFILE="$HOME/TDE_private/.pgpass_test"
unset TDE_CONFIG
python -c 'import psycopg' || python -m pip install --target "$PWD/.deps" -r requirements-db.txt
python -u check_catalogs.py
squeue -M notchpeak -u u6080952
```

Keep broker tokens in `~/TDE_private/credentials.env` and the database password
in the private passfile (mode 600). Once the catalog checks pass and no other
selector is using the cache, submit one test.

```bash
sbatch slurm/slurm_live.sbatch
```

Read `slurm-trig_tde_sara_suite-JOBID.out` using the returned job ID.
Tests write `~/TDE_selector_tests/outputs/trig_tde_sara_<profile>/<timestamp>/`.
Check `validation.json`, `atlas_status.csv`, `observing_candidates.csv` and
`candidate_audit.csv` for gaps, rank changes and rejection reasons.

## Light curves on a Mac

One interactive page covers all profiles. Use the test timestamp printed in
the log. In Mac Terminal, set `RUN` to that timestamp before copying the page.

```bash
echo "Enter the Utah run timestamp"
read -r RUN
scp "u6080952@granite1.chpc.utah.edu:TDE_selector_tests/outputs/_suite_runs/$RUN/light_curves.html" "$HOME/Downloads/TDE_$RUN.html" && open "$HOME/Downloads/TDE_$RUN.html"
```

For older four- or five-profile downloads, run
`python3 tools/review_tde.py ~/Downloads/TDE_20261231T101358-0700` from the Mac checkout.
To retrieve an older test directly, use `python3 tools/review_tde.py --fetch "$RUN"`.
Both commands reuse saved measurements. Reopen `light_curves.html` at any time.

For per-profile PDF plots, install `tools/requirements-review.txt` and run
`python3 -m tools.review_candidates --run-dir "$HOME/Downloads/TDE_$RUN/physical" --open`.
For offline tests install `tests/requirements-test.txt` and run `python -m pytest -q`.

## Daily deployment

Preview only with `python slurm/install_daily_schedule.py`. The proposed window
is 10:30–11:45 America/Denver. Queue delay shortens the available time.
Manual tests run independently of the daily window.

Before activation, verify the SDSS visual-inspection rule, northern footprint
and IR brightness policy. Publication also requires Milliquas, the configured
catalogs, complete coverage and four approved SAS directories. Confirm weights
and ingestion with the Collector team. Drafts are in `slurm/wiki.tsv` and
`slurm/collector_stanza.yaml`.

On Notchpeak, after testing and approval, `python slurm/install_daily_schedule.py --install`
backs up the schedule and replaces the managed entry. Check `scrontab -l` and
`TZ=America/Denver squeue -M notchpeak -u u6080952`. Keep the shared environment
and cache under `trig_tde_sara` until replacements are configured.

Daily snapshots go to `${DUE_ROOT}/selectors/u6080952/<selector>/<timestamp>/`.
The interactive page stays in `~/TDE_private/suite_runs/<timestamp>/`.
