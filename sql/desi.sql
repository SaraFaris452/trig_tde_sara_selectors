SELECT DISTINCT d.targetid::text AS "TARGETID", d.target_ra AS "TARGET_RA",
       d.target_dec AS "TARGET_DEC", coalesce(d.spectype,'') AS "SPECTYPE",
       coalesce(d.agn_maskbits,0) AS "AGN_MASKBITS", coalesce(d.zwarn,-1) AS "ZWARN",
       d.z AS "Z", d.mean_mjd AS "MEAN_MJD"
FROM jsonb_to_recordset(%s::jsonb) AS t(ra float8, dec float8, radius_deg float8)
JOIN triggerdb.agngal_desi_v1_0 d ON q3c_join(t.ra,t.dec,d.target_ra,d.target_dec,t.radius_deg)
WHERE d.agn_maskbits > 0 OR upper(trim(d.spectype))='QSO'
LIMIT 1000001
