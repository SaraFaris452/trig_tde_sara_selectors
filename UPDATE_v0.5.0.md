# v0.5.0 — SDSS-VI TDE candidate priorities and DESI DR1

Built from the supplied v0.4.7 repository. This release does not change
the daily schedule, time limit, collector schema or credentials.

## Changed/new files to upload

Replace these paths in the existing GitHub repository:

- selector.py
- config.yaml
- review_candidates.py
- README.md
- UTAH_SETUP.md
- MAC_SETUP.md
- VALIDATION.md
- .gitignore
- tests/test_selector.py

Add these new paths:

- desi_agn.py
- DESI_SETUP.md
- UPDATE_v0.5.0.md
- tests/test_v050.py

The ZIP includes the complete supplied project plus these changes. Do not
upload the private DESI FITS/index or output data. The supplied crossmatch
helper was used to understand the catalog and matching semantics; the
pipeline's own batch/index implementation needs no fitsio.

## Decisions

1. In the final observing list, request up to 40 targets, not 30; keep
   existing top-10 ATLAS and service request budgets.
2. Enforce at least two individually significant (S/N >= 5) quality-checked
   transient detections on at least two MJD nights within the 20-day active
   window. Keep provisional entries for possible enrichment, but they
   cannot be exported until the gate is met. The existing broker count
   query and strict <1 arcsec nuclear requirement remain.
3. DESI DR1 AGN/Galaxy VAC v1.0: after canonical matching, before ML/history
   retrieval, reject any 1-arcsec match with good-quality spectroscopic
   QSO/AGN evidence. All matching evidence rows are considered; ordinary
   catalog galaxies are not rejected. Ambiguous/composite/LINER-only,
   WISE-only, broad-line-only and poor-quality cases remain review flags.
   Incomplete sky/spectral coverage means non-match is not proof of an
   inactive host. The actual catalog must be obtained/built by the user.
   A missing required index fails rather than silently bypassing the veto.
4. New current_phase uses the latest independent flux change(s) to avoid
   treating a plateau following earlier brightening as an ongoing rise.
   Recent measured-blue rising objects rank first. At-peak candidates
   remain eligible; convincingly fading ones are ranked last rather than
   discarded (configurable exclude_fading). The strong-red veto and
   maximum statistically supported rise-rate threshold of 0.4 mag/day
   remain for the existing g/r/i/z rules.
5. Add ATLAS c-o <= 0 as a soft ranking colour fallback; it is not a
   stand-alone red veto. Keep same-survey near-simultaneous (<=1 day) colour,
   error <=0.25 mag, and established blue preference in g-r/r-i/i-z.
6. Long-rise evidence uses up to 120 days of already-saved photometry
   (no additional history request); a 0.08 bonus is earned by supported
   extended brightening in currently/possibly rising candidates. The
   discovery pool stays at 20 days. The within-tier base score now weights
   colour 0.55 and current rise evidence 0.45. This is a proposed starting
   configuration, not a fitted probability model.
7. Keep existing ML stellar >0.3 / QSO-family >0.5 veto logic and at most
   0.01 fresh ML P(TDE) boost. Missing ML remains eligible, with a flag.
8. Export compact selection_reasons.csv for all final targets; audit also
   records current_phase, plain-language reason, DESI classification and
   final disposition. Collector targets.csv schema and metadata file
   naming stay unchanged.

To reproduce legacy settings for comparison, use the old saved config
with the older ranking order `blue_rising_first`; newly introduced
default options keep old behavior when unset. Use the shipped v0.5.0
config.yaml for the new policy. The actual December 28 ranked/audit and
combined-photometry files were not provided, so the new rankings on that
dataset are not yet verified. No real DESI VAC or live survey requests
were used for local tests.

See DESI_SETUP.md before deploying and UTAH_SETUP.md for the rollout.

Validation: 204 automated offline tests passed (see VALIDATION.md).
