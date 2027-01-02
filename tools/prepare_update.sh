#!/usr/bin/env bash
# Stage release files on a new branch for review.
set -euo pipefail
src="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="$HOME/TDE_github_update_v070"
git clone https://github.com/SaraFaris452/trig_tde_sara_selectors.git "$dest"
cd "$dest"
git checkout -b selectors-v070
git rm --ignore-unmatch -- profiles/wise/config.yaml profiles/wise/README.md
while IFS= read -r name; do
  mkdir -p "$(dirname "$name")"
  cp "$src/$name" "$name"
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
profiles/atat/config.yaml
profiles/bhrf/README.md
profiles/bhrf/config.yaml
profiles/physical/README.md
profiles/physical/config.yaml
profiles/rise/README.md
profiles/rise/config.yaml
ps1_context.py
requirements-db.txt
requirements.txt
selector.py
selector_suite.py
slurm/collector_stanza.yaml
slurm/install_daily_schedule.py
slurm/daily.py
slurm/wiki.tsv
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
tests/test_rise.py
tests/test_profiles.py
tests/test_selector.py
tests/test_shortlist_context.py
tests/test_suite.py
tests/test_four.py
tests/test_v050.py
tools/prepare_update.sh
tools/requirements-review.txt
tools/review_candidates.py
tools/review_tde.py
tools/review_utah.sh
tools/run_local.sh
RELEASE_FILES
git --no-pager diff --cached --stat
echo "Review staged files in $dest."
