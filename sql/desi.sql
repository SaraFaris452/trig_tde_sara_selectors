SELECT DISTINCT d.targetid::text AS "TARGETID", d.target_ra AS "TARGET_RA",
       d.target_dec AS "TARGET_DEC", coalesce(d.spectype,'') AS "SPECTYPE",
       coalesce(d.agn_maskbits,0) AS "AGN_MASKBITS", coalesce(d.zwarn,-1) AS "ZWARN",
       d.z AS "Z", d.mean_mjd AS "MEAN_MJD"
FROM triggerdb.agngal_desi_v1_0 d
WHERE q3c_radial_query(d.target_ra,d.target_dec,%s::float8,%s::float8,%s::float8)
  AND (d.agn_maskbits > 0 OR upper(trim(d.spectype))='QSO')
LIMIT 1000001
