# trig_tde_sara_wise

Same candidate pool and physical ranking as the physical selector, with an additional 0.10 score penalty for a positional match to the Assef R90 WISE AGN catalog. WISE candidates are retained. Until WISE is configured, its ranking equals physical.

Each run: singular, up to 50 targets, SDSS-VI CSV + YAML.
SAS destination: ${DUE_ROOT}/selectors/u6080952/trig_tde_sara_wise/<timestamp>/
Input acquisition and catalog checks are shared by all four profiles. Run from the repository root, not as four independent network jobs.

PS1 Stack and PS1-PSC provide the nearest source offset and morphology for review. They leave this selector’s cuts and ranking unchanged.
