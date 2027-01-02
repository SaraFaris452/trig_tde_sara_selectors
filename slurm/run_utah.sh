#!/usr/bin/env bash
# Test by default. --publish-run is reserved for the approved daily scheduler.
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export DUE_ROOT="${DUE_ROOT:-/uufs/chpc.utah.edu/common/home/sdss10/sdss6work/due}"
export PYTHONPATH="$repo_dir/.deps${PYTHONPATH:+:$PYTHONPATH}"
old_repo="$DUE_ROOT/selectors/u6080952/trig_tde_sara"
default_python="$repo_dir/.venv/bin/python"
if [[ ! -x "$default_python" ]]; then default_python="$old_repo/.venv/bin/python"; fi
python_bin="${TDE_PYTHON:-$default_python}"
if [[ -z "${PGPASSFILE:-}" && -r "$HOME/TDE_private/.pgpass_test" ]]; then
  export PGPASSFILE="$HOME/TDE_private/.pgpass_test"
fi
[[ -x "$python_bin" ]] || { echo "No working Python environment. See README.md."; exit 1; }
cache="${TDE_CACHE_DIR:-$old_repo/cache}"
config="${TDE_CONFIG:-$repo_dir/config.yaml}"
env_file="${TDE_ENV_FILE:-$HOME/TDE_private/credentials.env}"
if [[ "${1:-}" == "--publish-run" ]]; then
  shift
  [[ $# -eq 0 ]] || { echo "No extra options permitted for live publication"; exit 1; }
  exec "$python_bin" "$repo_dir/slurm/daily.py" "$repo_dir/selector.py" --mode live --config "$config" --env-file "$env_file" \
    --cache-dir "$cache" --output-root "$DUE_ROOT/selectors/u6080952" \
    --suite-work-root "$HOME/TDE_private/suite_runs" --publish
fi
exec "$python_bin" "$repo_dir/selector.py" --mode live --config "$config" --env-file "$env_file" \
  --cache-dir "$cache" --output-root "$HOME/TDE_selector_tests/outputs" "$@"
