"""Gaia DR3 positional/astrometric evidence; default is review-only."""
from pathlib import Path
import numpy as np
import pandas as pd
from astropy.coordinates import SkyCoord, search_around_sky
from astropy import units as u
from desi_agn import valid_positions

COLUMNS=["source_id","ra","dec","parallax","parallax_over_error","pmra","pmdec","pmra_error","pmdec_error"]
def checked_index(path):
    p=Path(path)
    if not p.is_file():
        raise FileNotFoundError("Gaia index missing: "+str(p))
    if not set(COLUMNS)<=set(pd.read_csv(p,nrows=0)):
        raise ValueError("Gaia index lacks required astrometric columns")
    return p

def match_rows(candidates, rows, radius=1., sigma=5., configured=True):
    out=candidates.copy()
    defaults={"gaia_match":False,"gaia_stellar_evidence":False,"gaia_status":"no_gaia_match" if configured else "not_configured",
              "gaia_source_id":"","gaia_sep_arcsec":np.nan,"gaia_parallax":np.nan,"gaia_parallax_over_error":np.nan,
              "gaia_pmra":np.nan,"gaia_pmdec":np.nan,"gaia_pm_significance":np.nan,"gaia_ruwe":np.nan,
              "gaia_n_matches":0}
    for k,v in defaults.items():
        out[k]=v
    if not configured or out.empty or rows.empty:
        return out
    if not set(COLUMNS)<=set(rows):
        raise ValueError("Gaia result lacks required astrometric columns")
    ra,dec=[pd.to_numeric(out[k],errors="coerce").to_numpy(float) for k in ("ra","dec")]
    a,b=[pd.to_numeric(rows[k],errors="coerce").to_numpy(float) for k in ("ra","dec")]
    valid=valid_positions(ra,dec); good=valid_positions(a,b)
    if not valid.any() or not good.any():
        return out
    part=rows.loc[good].reset_index(drop=True)
    i,j,sep,_=search_around_sky(SkyCoord(ra[valid]*u.deg,dec[valid]*u.deg),
                               SkyCoord(a[good]*u.deg,b[good]*u.deg),radius*u.arcsec,storekdtree=False)
    idxs=out.index[valid]; matches={}
    for l,r,d in zip(i,j,sep.arcsec):
        row=part.iloc[r]
        num=lambda key: pd.to_numeric(row.get(key,np.nan),errors="coerce")
        pmra,pmdec,er,ed=[num(k) for k in ("pmra","pmdec","pmra_error","pmdec_error")]
        sig=float(np.hypot(pmra/er,pmdec/ed)) if er>0 and ed>0 and np.isfinite(pmra) and np.isfinite(pmdec) else np.nan
        plx,p_sig,ruwe=num("parallax"),num("parallax_over_error"),num("ruwe")
        strong=bool((plx>0 and p_sig>=sigma) or sig>=sigma)
        # RUWE unavailable or poor = still flag, never assume reliable stellar astrometry.
        reliable=strong and np.isfinite(ruwe) and 0<ruwe<1.4
        value={"gaia_match":True,"gaia_stellar_evidence":strong,
               "gaia_status":"strong_astrometric_evidence_good_ruwe" if reliable else
                             "significant_astrometry_review" if strong else "positional_match_only",
               "gaia_source_id":str(row.source_id),"gaia_sep_arcsec":float(d),
               "gaia_parallax":plx,"gaia_parallax_over_error":p_sig,"gaia_pmra":pmra,"gaia_pmdec":pmdec,
               "gaia_pm_significance":sig,"gaia_ruwe":ruwe}
        matches.setdefault(idxs[l],[]).append((float(d),value))
    for idx,found in matches.items():
        # Report nearest counterpart; all matches counted to flag crowding.
        vals=min(found,key=lambda x:x[0])[1]
        vals["gaia_n_matches"]=len(found)
        for k,v in vals.items():
            out.at[idx,k]=v
    return out
