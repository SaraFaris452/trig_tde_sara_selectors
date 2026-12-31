# SDSS-VI TDE selectors · v0.6.6

One run retrieves recent transients and checks the catalogs once. All five
profiles share the ATLAS top 10 and each returns up to 50 targets.

| Profile | Ranking |
|---|---|
| [C1 physical](profiles/physical/README.md) | Blue color and current rise, with a long-rise bonus |
| [C2 WISE](profiles/wise/README.md) | C1 minus 0.10 for a WISE R90 AGN match |
| [C3 ATAT](profiles/atat/README.md) | C1 plus 0.10 × ATAT P(TDE) |
| [C4 BHRF](profiles/bhrf/README.md) | C1 plus 0.10 × BHRF P(TDE) |
| [C5 rise](profiles/rise/README.md) | C1 plus a bonus for significant brightening in one filter |

Milliquas and WISE are pending. C2 matches C1 until WISE is connected.
The SDSS QSO veto provisionally requires has_vi=1 and positive finite z_vi.
Confirm this interpretation and the provisional Dec ≥ −25° cut before deployment.

## Utah setup

First checkout only, from your Utah home directory

```bash
git clone https://github.com/SaraFaris452/trig_tde_sara_selectors.git ~/TDE_selector_suite
```

From the checkout on Utah

```bash
cd ~/TDE_selector_suite
git pull --ff-only
export DUE_ROOT="${DUE_ROOT:-/uufs/chpc.utah.edu/common/home/sdss10/sdss6work/due}"
source "$DUE_ROOT/selectors/u6080952/trig_tde_sara/.venv/bin/activate"
export PYTHONPATH="$PWD/.deps${PYTHONPATH:+:$PYTHONPATH}"
python -c 'import psycopg' || python -m pip install --target "$PWD/.deps" -r requirements-db.txt
python -u check_catalogs.py
```

The read-only check asks for the database password and reports indexes and
timings for two positions. It uses Q3C cones for DESI, SDSS, Gaia and PS1
Stack, with PS1-PSC joined by object ID. For Slurm, configure private libpq
authentication (e.g. ~/.pgpass with mode 600) on Utah. Keep broker credentials
in ~/TDE_private/credentials.env. Never commit passwords or catalog extracts.

## Run once

Check for an active daily job first. Both versions share the production cache.
Wait for a running selector to finish before submitting.

```bash
squeue -M notchpeak -u u6080952
sbatch slurm/slurm_live.sbatch
```

Save the printed job ID. Check it with `sacct -M notchpeak -j JOBID`.
The log is `slurm-trig_tde_sara_suite-JOBID.out`. Find the latest run with

```bash
ls -dt ~/TDE_selector_tests/outputs/trig_tde_sara_physical/20*T* | head -1
```

All profiles use that timestamp under ~/TDE_selector_tests/outputs/.
Read ranked_candidates.csv, selection_reasons.csv, candidate_audit.csv and
validation.json. Test metadata ends in _draft.yaml. The _targets.csv file
retains the SDSS-VI format. A draft may have incomplete input coverage.

## Download one run on your Mac

Replace RUN_ID with the Utah timestamp. This downloads all five profiles.

```bash
RUN=RUN_ID
mkdir -p "$HOME/TDE_selector_runs/utah/$RUN"
for profile in physical wise atat bhrf rise; do
  dest="$HOME/TDE_selector_runs/utah/$RUN/$profile"
  mkdir -p "$dest"
  scp -r "u6080952@granite1.chpc.utah.edu:TDE_selector_tests/outputs/trig_tde_sara_${profile}/$RUN/." "$dest/"
done
```

For optional plots, install `python -m pip install -r tools/requirements-review.txt`
in a Mac virtual environment. From the checkout run
`python tools/review_candidates.py --run-dir "$HOME/TDE_selector_runs/utah/$RUN/physical" --open`.
For offline tests install tests/requirements-test.txt and run `python -m pytest -q`.

## Shared selection

TNS-reported active objects, 20-day window, Sherlock NT or SN, offset <1″,
two significant detections on separate MJD nights and latest magnitude ≤21.
Exclude known TNS TDEs, SNe, AGNs and stars, spectroscopic AGN matches,
strongly red sources and excessively rapid rises. Prefer blue, rising objects.
Recent discoveries with 2–4 detections, brightness near maximum and
constraining upper limits can raise priority. Older measurements, repeated
prior variability and a single high AGN probability lower priority.
Peaking and fading objects remain eligible. Colors use g−r, r−i, i−z and a
ranking-only c−o fallback. Gaia astrometry and PS1 morphology flag cases
for review across the combined shortlists. ML alone rejects only with fresh complete ATAT and BHRF agreement
on the same counterpart for stellar probability >0.6 or AGN probability >0.7.

<details>
<summary>Catalog options and later daily deployment</summary>

For private local alternatives set the corresponding context.*_db_sql paths
to null and configure *_file. Use desi_agn.py to build the DESI index and
agn_catalogs.py for SDSS, Milliquas or WISE. The WISE input must be an
R90-selected list with source_id,ra,dec. Milliquas accepts v8 fixed-width
text or a CSV with ra,dec,name,type,z,cite,zcite. Offline replay requires
local inputs or explicit missing-catalog test settings.

The suite currently requires all configured publication gates including
Milliquas and WISE, footprint and IR confirmation, and complete input coverage.
Coordinate the five SAS directories, nuclear category, weights and ingestion
with the Collector team. See slurm/collector_stanza.yaml for proposed entries.

Preview with `python slurm/install_daily_schedule.py`. Only after testing and
approval, on Notchpeak, use `python slurm/install_daily_schedule.py --install`.
This replaces the previous managed entry and backs it up. Verify with
`scrontab -l` and `TZ=America/Denver squeue -M notchpeak -u u6080952`.
The requested time is 11:00 Utah local time. Queuing may delay execution.
Production writes singular snapshots under
`${DUE_ROOT}/selectors/u6080952/<selector>/<timestamp>/`.

</details>
