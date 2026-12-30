SELECT DISTINCT g.source_id::text AS source_id, g.ra, g.dec, g.parallax,
       g.parallax_over_error, g.pmra, g.pmdec, g.pmra_error, g.pmdec_error, g.ruwe
FROM catalogdb.gaia_dr3_source g
WHERE q3c_radial_query(g.ra,g.dec,%s::float8,%s::float8,%s::float8)
LIMIT 1000001
