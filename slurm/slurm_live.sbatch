#!/bin/bash -l
#SBATCH --job-name=trig_tde_sara_suite
#SBATCH --clusters=notchpeak
#SBATCH --account=sdss-np
#SBATCH --partition=sdss-np
#SBATCH --qos=sdss-np
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=01:15:00
#SBATCH --output=slurm-%x-%j.out
#SBATCH --open-mode=append
#SBATCH --export=ALL

set -eo pipefail
tde_lmod_root=/uufs/chpc.utah.edu/sys/installdir/lmod/9.4.2-r8
for tde_init in "$tde_lmod_root/init/bash" "$tde_lmod_root/lmod/init/bash" "$tde_lmod_root/lmod/lmod/init/bash"; do
    if [[ -r "$tde_init" ]]; then
        source "$tde_init"
        break
    fi
done
if type module >/dev/null 2>&1; then
    module load python/3.12.4 || echo "Checking the configured Python environment instead."
fi
export DUE_ROOT="${DUE_ROOT:-/uufs/chpc.utah.edu/common/home/sdss10/sdss6work/due}"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1
cd "${SLURM_SUBMIT_DIR:-$HOME/TDE_selector_suite}"
if [[ ! -r "${TDE_ENV_FILE:-$HOME/TDE_private/credentials.env}" ]]; then
    echo "Missing private credentials: ~/TDE_private/credentials.env"
    exit 1
fi
exec bash ./slurm/run_utah.sh "$@"
