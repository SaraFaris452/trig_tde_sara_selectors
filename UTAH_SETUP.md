# Utah: first setup, one real test, then daily run

## 1. Clone once (after uploading to GitHub)
```bash
cd ~
git clone https://github.com/SaraFaris452/trig_tde_sara_selectors.git TDE_selector_suite
cd ~/TDE_selector_suite
```
Use your actual repository URL if different. Set selector.repo in config.yaml.
The scripts reuse the original production .venv, cache and private credentials
under the existing SDSS directory; do not run the old and new jobs simultaneously.
Do not install a new schedule yet. See CATALOG_SETUP.md.

For PS1 install requirements-db.txt in the selector environment and check sdss6db access as described in CATALOG_SETUP.md.

## 2. Submit one real test (not demo)
```bash
sbatch slurm_live.sbatch --allow-missing-catalogs
squeue -M notchpeak -u u6080952
```
Use returned JOBID in `sacct -M notchpeak -j JOBID` or
`tail -f slurm-trig_tde_sara_suite-JOBID.out`. Missing catalogs are flagged;
this draft test may exit 3 but still returns real targets. After DESI, SDSS and Gaia database files are configured, omit the override.
Milliquas and WISE can be added later; no WISE penalty is applied without WISE. If the old job is currently running, wait.

## 3. Find and download results
```bash
ls -lt ~/TDE_selector_tests/outputs/trig_tde_sara_physical
ls ~/TDE_selector_tests/outputs
```
All four use the same run-ID. From your Mac (not inside SSH):
```bash
mkdir -p ~/TDE_selector_runs/utah
scp -r u6080952@granite1.chpc.utah.edu:TDE_selector_tests/outputs/ ~/TDE_selector_runs/utah/
```
Inspect ranked_candidates.csv, candidate_audit.csv, selection_reasons.csv,
validation.json and the SDSS target CSV for each profile.

## 4. Daily only after approval
Ask Tom to register/create the four unique directories under
${DUE_ROOT}/selectors/u6080952/ (README table). Confirm north footprint,
IR class policy, all five catalog sources/access, complete live test, ingestion and status R.
Set suite.footprint_confirmed and observing.ir_policy_confirmed only after
confirmation. Production uses --publish, writes complete data under each
selector directory, and exposes _meta.yaml only after all four validate.

Preview (no change):
```bash
python install_daily_schedule.py
```
After all readiness checks, on Notchpeak:
```bash
export SLURM_CONF=/uufs/notchpeak.peaks/sys/var/slurm/etc/slurm.conf
python install_daily_schedule.py --install
scrontab -l
TZ=America/Denver squeue -M notchpeak -u u6080952
```
This deliberately replaces the existing managed daily block rather than
duplicating it; saved backup is private. Verify 11:00 eligible time and
actual start/finish. Queueing can delay the run. Do not use it before approval.
