# SDSS-VI TDE selector suite v0.6.1

One Lasair/ALeRCE/TNS discovery and light-curve run; one shared ATLAS top-10
enrichment; four separate singular TRIGGER snapshots, each with up to 50 targets.
All retain the existing SDSS-VI target CSV columns, magnitude triples and
metadata schema. Scores are ranking scores, not calibrated TDE probabilities.

| Selector (unique Collector name) | Physical and confirmed-AGN/ML cuts | Extra rank adjustment |
|---|---|---|
| trig_tde_sara_physical | Yes | None |
| trig_tde_sara_wise | Yes | WISE R90 AGN match: −0.10 |
| trig_tde_sara_atat | Yes | +0.10 × ATAT P(TDE) |
| trig_tde_sara_bhrf | Yes | +0.10 × BHRF P(TDE) |

Shared cuts: nuclear offset <1 arcsec; TNS-reported active transient, Sherlock
NT or SN; reject confirmed TNS TDE/SN/AGN/stellar classes; two significant
detections on separate MJD nights; newest confirmed mag ≤21; recent 20-day
activity; exclude strongly red or excessively fast-rising objects. Prefer
blue and currently rising candidates, with a supported long rise bonus.
Peak and fading candidates remain eligible at lower priority. g−r, r−i,
i−z are primary colors; c−o is ranking-only. Dec ≥−25° is a provisional
northern cut, **not the official SDSS footprint**. ML veto only when both
fresh complete ATAT and BHRF models of the same native counterpart agree
on stellar family P>0.6 or AGN family P>0.7. Missing/one-model evidence is
flagged, never vetoed. No ML SN-only veto. WISE-only AGN evidence never vetoes.
ML bonus/penalty changes ranking within the physical priority tier. Gaia DR3
match is shared by all: flag significant positive parallax or proper motion
(approximate 5σ), not a hard veto; simple Gaia proximity is not stellar proof.

## PS1 review across all four selectors
The suite makes one shared spatial query to PS1 Stack and joins PS1-PSC by
object ID. Review the nearest separation, point-source score and other
neighbours in candidate_audit.csv or selection_reasons.csv. These checks
leave the Sherlock offset cut, priorities and Collector CSV unchanged.
See [PS1 setup](CATALOG_SETUP.md#ps1-stack-and-psc) before a live run.

## Setup and real test
See [UTAH_SETUP.md](UTAH_SETUP.md) and [CATALOG_SETUP.md](CATALOG_SETUP.md).
No credentials or catalogs are included. Set `selector.repo` to your new
GitHub location. DESI and SDSS may use existing sdss6db tables once the
schema and query mapping are verified. Gaia likewise uses sdss6db. Local index
matching is also supported. Milliquas and WISE are deferred: until WISE is
configured, the WISE selector has the same ranking as physical.

From the cloned repository on Utah:
```bash
sbatch slurm_live.sbatch --allow-missing-catalogs
squeue -M notchpeak -u u6080952
```
A real live run; missing catalogs explicitly recorded and never published.
A full test omits `--allow-missing-catalogs` after the three initial database catalog sources are
configured. Test output: `~/TDE_selector_tests/outputs/<selector>/<run-id>/`.
Each has target CSV, ranked list, full audit, selection reasons and draft YAML.

## Publication readiness
Do not activate the new daily schedule until all four names/directories are
approved by TRIGGER, all five catalog sources are verified/configured, footprint/IR policy
confirmed, the real run validated and Collector ingestion/weights/status R
confirmed. One scheduler entry replaces the old managed entry when deliberately
installed; 11:00 Utah local time. The old production run is not changed by
cloning or testing this repository. See UTAH_SETUP.md.
