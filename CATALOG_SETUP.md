# Catalogs: test first, no large transfers required for database catalogs

The TRIGGER wiki lists:
- `trigger.agngal_desi_v1_0`
- `catalogdb.sdss_dr20_qso_prop_v6_2_1`
- `catalogdb.gaia_dr3_source`
- `trigger.ps1_stack_object` and `trigger.ps1_psc`

These are already loaded. **Verify schema and spatial indexes before assuming
column names or using an AGN veto.** From Utah:
```bash
psql -U sdss_user -h operations.sdss.org -d sdss6db -f inspect_sdss6db.sql > sdss6db_schema.txt
```
Use the read-only account; type the wiki password when prompted. Send the schema
output to finalize the three indexed positional SQL queries. Do not share passwords.
If the database is reachable from login but not compute nodes, use compact
private indexes instead. Do not upload any large catalog to GitHub.

## Database option (after verification)
The optional adapter uses libpq environment or a private ~/.pgpass file,
a read-only transaction and a timeout; install requirements-db.txt in the
environment only when you choose this route. Configure `context.desi_agn_db_sql`
, `context.sdss_agn_db_sql` and `context.gaia_db_sql` to verified SQL files. A query must bind one
`%s` JSON array of ra, dec, radius_deg and return nearby rows; the DESI query
must alias the eight exact native names in desi_agn.INDEX_COLUMNS. The SDSS
query must return normalized agn_catalogs.COLUMNS, with spectroscopic quality
and classification verified. Gaia must return gaia_context.COLUMNS, optionally
RUWE for reviewing astrometric reliability, with only nearby matches. **SQL mappings not supplied until actual column
and index descriptions are known.** Do not run guessed broad table scans.
For local fallback, set SQL paths null and provide the corresponding files.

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
A single Q3C join retrieves stack neighbours within 2 arcsec of the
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
