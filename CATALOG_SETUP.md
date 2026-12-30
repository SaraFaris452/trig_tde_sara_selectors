# Utah database checks

Run `python check_catalogs.py` from the checkout using the selector environment
with requirements-db.txt installed. The script asks for the read-only password
if needed and tests two sky positions. Empty matches are valid. A login-node
check does not establish Slurm compute-node access. For batch use, configure
private libpq credentials outside Git. Keep passwords out of config.yaml.

The suite uses these read-only queries once per shared candidate pool.

| Catalog | Input | Policy |
|---|---|---|
| DESI | triggerdb.agngal_desi_v1_0 | 1 arcsec, existing quality and AGN-mask rules |
| SDSS | catalogdb.sdss_dr20_qso_prop_v6_2_1 | 1 arcsec, provisional QSO veto described below |
| Gaia | catalogdb.gaia_dr3_source | 1 arcsec, review only |
| PS1 | triggerdb.ps1_stack_object and triggerdb.ps1_psc | 2 arcsec, review only |

The QSO table lacks an explicit confirmation field. The provisional SDSS rule
uses QSO table membership plus has_vi=1 and a positive finite z_vi as a proxy
for a visually inspected QSO. Other matches are flagged. Verify this assumption
with the catalog owner before using the veto for production. This table does
not cover all AGNs. The PS1 query filters primaryDetection=1 and joins by objID.

For local fallback or offline replay, set the three *_db_sql entries to null
and supply local extracts. For a partial offline replay, also set
desi_agn_required to false and pass --allow-missing-catalogs. The optional
Milliquas and WISE inputs remain deferred for draft tests.

## Local inputs (optional fallback)
Milliquas and WISE can remain unconfigured for draft testing; set their paths
when ready. Publication of all four requires full catalog coverage.
- DESI: existing index generated with `python desi_agn.py agngal_desi.fits --output ~/TDE_private/desi_dr1_agn_index.csv`.
  Good-quality spectroscopic evidence/QSO veto only (existing v0.5 policy).
- SDSS: CSV of specobjid,ra,dec,class,z,zwarning, optional bptclass (MPA-JHU)
  with authoritative classifications; QSO good ZWARNING or BPT=4 AGN is veto.
  Composite/LINER/low-quality QSO evidence flagged. Do not use ordinary galaxies
  as AGNs. The table on the wiki is a quasar catalog; it may not cover all Seyferts.
- Milliquas: author fixed-width text v8 or CSV of ra,dec,name,type,z,cite,zcite.
  Q/A/K with positive redshift and citations are treated as confirmed; uncertain
  types (including N, BL Lac without validated spec provenance) are flagged.
- WISE: **Assef et al. (2018) R90 selected AGN list**, CSV of source_id,ra,dec;
  not all AllWISE sources. WISE-only candidates are a rank penalty, not a veto.

Builders after data has been verified:
```bash
python agn_catalogs.py sdss sdss_input.csv --output ~/TDE_private/sdss_agn_index.csv
python agn_catalogs.py milliquas milliquas.txt --output ~/TDE_private/milliquas_agn_index.csv
python agn_catalogs.py wise wise_r90.csv --output ~/TDE_private/wise_agn_index.csv
```
DESI, SDSS, Milliquas match radius 1 arcsec; WISE 2 arcsec (configurable).
Gaia 1 arcsec, approximate 5σ astrometry for review only (proper-motion covariance not used; very high proper-motion stars may move outside the radius between Gaia and transient epochs).
A match is positional evidence, not proof of host identity. No match is not
proof of inactivity. The indexes are never bundled with the repository.

## PS1 Stack and PSC

Live runs use the read-only sdss6db connection. Install the driver in the
selector environment with `python -m pip install -r requirements-db.txt`.
Configure credentials privately using libpq. Run inspect_sdss6db.sql to
check table visibility and Q3C availability. No full PS1 download is needed.

The code resolves case and underscore variants of raStack, decStack,
objID and ps_score. It filters primaryDetection when present. If that
column is absent, confirm that the loaded stack table was prefiltered.
Q3C cone searches retrieve stack neighbours within 2 arcsec of the
transient. The left join on objID keeps stack sources lacking a PSC score.
Check ps1_neighbours for every match. The closest stack source is a possible
counterpart. A galaxy association still requires review.

The [PS1-PSC documentation](https://archive.stsci.edu/prepds/ps1-psc/)
defines the score direction. A score near 1 indicates point-like morphology.
The adjustable 0.90 review threshold has no effect on ranking or eligibility.
A missing score stays empty. A query failure records query_failed and a
source issue, leaving the run in draft under the existing publication checks.

For local tests set context.ps1_file to a joined regional CSV with
objid,ra,dec,ps_score and optional primaryDetection. Use ICRS degrees and
preserve IDs as strings. Offline replay reuses saved PS1 evidence at the
original radius unless a local extract is supplied. Set context.ps1_enabled
to false to disable these checks.

## Checking the Utah query plans

From the Utah checkout with your existing Python environment activated, run

```bash
export PYTHONPATH="$HOME/TDE_selector_suite/.deps${PYTHONPATH:+:$PYTHONPATH}"
python -u check_catalogs.py
```

The test prints each query label, indexes used and elapsed seconds. It
uses two test positions. The full run uses up to eight positions per batch.
The suite checks EXPLAIN for the first batch of each size per catalog.
If the plan includes a sequential scan or lacks an index, the suite retries
single cones and stops that catalog lookup if the single plan also fails.
This checks representative plans. Later batches can still have different
plans. The statement timeout stays at 60 seconds. The elapsed-time check
also stops new batches once the catalog budget is exhausted.

All three SQL files now accept three bound numbers in order (RA, Dec,
radius in degrees). Install the SQL files together with db_catalogs.py and
ps1_context.py. The physical cuts and positional radii have not changed.
