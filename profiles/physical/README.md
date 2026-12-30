# trig_tde_sara_physical

Physical selection with color/current-rise/long-rise ranking only. Shared DESI, SDSS, and Milliquas confirmed-AGN cut; shared conservative ATAT+BHRF contaminant consensus, Gaia astrometry review, TNS/Sherlock and photometric cuts. No TDE ML bonus or WISE penalty.

Each run: singular, up to 50 targets, SDSS-VI CSV + YAML.
SAS destination: ${DUE_ROOT}/selectors/u6080952/trig_tde_sara_physical/<timestamp>/
Input acquisition and catalog checks are shared by all four profiles. Run from the repository root, not as four independent network jobs.

PS1 Stack and PS1-PSC provide the nearest source offset and morphology for review. They leave this selector’s cuts and ranking unchanged.
