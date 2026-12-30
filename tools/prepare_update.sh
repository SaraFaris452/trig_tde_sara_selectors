#!/usr/bin/env bash
# Run from an extracted release. Prepare a fresh local branch and stop before committing.
set -euo pipefail
source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="$HOME/TDE_github_update_v064"
if [[ -e "$dest" ]]; then echo "Already exists: $dest. No changes made."; exit 1; fi
git clone https://github.com/SaraFaris452/trig_tde_sara_selectors.git "$dest"
cd "$dest"
git checkout -b cleanup-v064
# Only retire known paths from prior suite releases. Previous commits retain them.
git rm --ignore-unmatch -- CATALOG_SETUP.md DESI_SETUP.md MAC_SETUP.md UPDATE_v0.2.0.md UPDATE_v0.3.0.md UPDATE_v0.4.0.md UPDATE_v0.4.1.md UPDATE_v0.4.2.md UPDATE_v0.4.3.md UPDATE_v0.4.5.md UPDATE_v0.4.6.md UPDATE_v0.4.7.md UPDATE_v0.5.0.md UPDATE_v0.6.0.md UPDATE_v0.6.1.md UPDATE_v0.6.3.md UTAH_SETUP.md VALIDATION.md data/desi_agn.csv data/ea_ml.csv data/ea_spectroscopic.csv data/ep_notices.jsonl data/known_tdes.csv examples/collector_stanza.yaml inspect_sdss6db.sql install_daily_schedule.py requirements-review.txt requirements-test.txt review_candidates.py review_utah.sh run_local.sh run_utah.sh slurm_daily.scrontab slurm_live.sbatch
while IFS= read -r name; do
  mkdir -p "$(dirname "$name")"
  cp "$source_dir/$name" "$name"
  git add -- "$name"
done <<'RELEASE_FILES'
.env.example
.gitignore
README.md
agn_catalogs.py
check_catalogs.py
config.yaml
db_catalogs.py
desi_agn.py
gaia_context.py
profiles/atat/README.md
profiles/bhrf/README.md
profiles/physical/README.md
profiles/wise/README.md
ps1_context.py
requirements-db.txt
requirements.txt
selector.py
selector_suite.py
slurm/collector_stanza.yaml
slurm/install_daily_schedule.py
slurm/run_utah.sh
slurm/slurm_daily.scrontab
slurm/slurm_live.sbatch
sql/desi.sql
sql/gaia.sql
sql/inspect_sdss6db.sql
sql/sdss.sql
tests/config_v050.yaml
tests/conftest.py
tests/requirements-test.txt
tests/test_bounded_pipeline.py
tests/test_cones.py
tests/test_db062.py
tests/test_metadata_format.py
tests/test_ps1.py
tests/test_review_candidates.py
tests/test_selector.py
tests/test_suite.py
tests/test_v050.py
tools/prepare_update.sh
tools/requirements-review.txt
tools/review_candidates.py
tools/review_utah.sh
tools/run_local.sh
RELEASE_FILES
git diff --cached --stat
echo "Review staged files in $dest. Nothing has been pushed."
