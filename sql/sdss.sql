-- Provisional QSO catalogue policy. Verify the VI flag with the catalogue owner before deployment.
SELECT DISTINCT q.id::text AS source_id, q.ra, q.dec,
       CASE WHEN q.has_vi=1 AND q.z_vi>0 AND q.z_vi<'Infinity'::float8
            THEN 'confirmed' ELSE 'ambiguous' END AS evidence,
       concat('QSO catalogue, has_vi=',coalesce(q.has_vi::text,'unknown'),', z_vi=',coalesce(q.z_vi::text,'unknown')) AS classification,
       CASE WHEN q.has_vi=1 AND q.z_vi>0 AND q.z_vi<'Infinity'::float8 THEN q.z_vi
            WHEN q.z_sys>0 AND q.z_sys<'Infinity'::float8 THEN q.z_sys END AS redshift,
       concat('sdss_dr20_qso_prop_v6_2_1, MJD=',q.mjd,', sdss_id=',q.sdss_id) AS reference
FROM catalogdb.sdss_dr20_qso_prop_v6_2_1 q
WHERE q3c_radial_query(q.ra,q.dec,%s::float8,%s::float8,%s::float8)
LIMIT 1000001
