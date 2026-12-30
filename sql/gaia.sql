SELECT DISTINCT g.source_id::text AS source_id, g.ra, g.dec, g.parallax,
       g.parallax_over_error, g.pmra, g.pmdec, g.pmra_error, g.pmdec_error, g.ruwe
FROM jsonb_to_recordset(%s::jsonb) AS t(ra float8, dec float8, radius_deg float8)
JOIN catalogdb.gaia_dr3_source g ON q3c_join(t.ra,t.dec,g.ra,g.dec,t.radius_deg)
LIMIT 1000001
