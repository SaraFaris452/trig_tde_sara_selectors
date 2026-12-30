# v0.6.0
- Four separate rankings, one data acquisition/ATLAS run; max 50 each.
- Shared conservative AGN evidence, consensus contaminant ML veto, confirmed TNS TDE exclusion.
- Unique TRIGGER names and unchanged CSV/meta schema. Draft-by-default tests.
- Dec ≥−25° provisionally; needs official footprint confirmation.
- Optional database adapter for SDSS/DESI/Gaia; SQL mappings still need schema verification. Gaia astrometry review flag shared, no Gaia-only veto. Milliquas/WISE deferred for draft testing.
- New Slurm test and daily schedule templates; no schedule installed.
- Validation: 214 offline tests passed; separate synthetic suite publication
  test verifies all four schema-compatible markers and the shared timestamp.
  No live broker/ATLAS/SDSS database/Collector test has been performed on Utah.
