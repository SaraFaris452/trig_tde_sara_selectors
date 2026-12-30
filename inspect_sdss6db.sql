-- Read-only schema discovery; no catalog download and no writes.
SELECT table_schema, table_name, column_name, data_type
FROM information_schema.columns
WHERE (table_schema,table_name) IN
(('triggerdb','agngal_desi_v1_0'),('catalogdb','sdss_dr20_qso_prop_v6_2_1'),('catalogdb','gaia_dr3_source'),
 ('triggerdb','ps1_stack_object'),('triggerdb','ps1_psc'))
ORDER BY table_schema,table_name,ordinal_position;
SELECT schemaname,tablename,indexname,indexdef
FROM pg_indexes
WHERE (schemaname,tablename) IN
(('triggerdb','agngal_desi_v1_0'),('catalogdb','sdss_dr20_qso_prop_v6_2_1'),('catalogdb','gaia_dr3_source'),
 ('triggerdb','ps1_stack_object'),('triggerdb','ps1_psc'));
SELECT extname FROM pg_extension WHERE extname IN ('q3c','pg_sphere');
