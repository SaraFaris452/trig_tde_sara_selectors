# trig_tde_sara_atat

Same shared cuts and physical priority tiers. Adds 0.10 × fresh P(TDE) from the full ATAT model. Missing or stale probabilities add zero. No BHRF TDE bonus and no WISE penalty.

Each run: singular, up to 50 targets, SDSS-VI CSV + YAML.
SAS destination: ${DUE_ROOT}/selectors/u6080952/trig_tde_sara_atat/<timestamp>/
Input acquisition and catalog checks are shared by all four profiles. Run from the repository root, not as four independent network jobs.

PS1 Stack and PS1-PSC provide the nearest source offset and morphology for review. They leave this selector’s cuts and ranking unchanged.
