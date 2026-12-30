# v0.6.3 — Utah database performance update

The original Gaia join planned a sequential scan over about 1.81 billion
rows. The individual cone plan on Utah used gaia_dr3_source_q3c_ang2ipix_idx.
This release uses small batches of independent Q3C cone searches for Gaia,
DESI, SDSS and PS1 Stack. PSC scores still join on object ID. The suite
retains one shared catalog pass for all four profiles.

Run check_catalogs.py on Utah before a one-off Slurm test. See CATALOG_SETUP.md.
No changes to the schedule, science cuts, ranking rules or Collector format.
