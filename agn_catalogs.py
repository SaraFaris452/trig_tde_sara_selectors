"""Local evidence-index builders and bounded positional cross-matches."""
import argparse
from pathlib import Path
import tempfile
import numpy as np
import pandas as pd
from astropy.coordinates import SkyCoord, search_around_sky
from astropy import units as u
from desi_agn import valid_positions

COLUMNS = ["source_id", "ra", "dec", "evidence", "classification", "redshift", "reference"]
EVIDENCE = {"confirmed", "ambiguous", "wise_candidate"}

def checked_index(path, allow_empty=False):
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Catalog index missing: {path}")
    data = pd.read_csv(path, nrows=1)
    if not set(COLUMNS) <= set(data) or (data.empty and not allow_empty):
        raise ValueError(f"Invalid or empty catalog index: {path}")
    return path

def build_index(catalogue, source, output):
    source, output = Path(source).expanduser(), Path(output).expanduser()
    if source.resolve() == output.resolve():
        raise ValueError("Input and output must differ")
    if catalogue == "milliquas" and source.suffix.lower() != ".csv":
        # Milliquas v8 fixed-width layout, 1-based positions in the README.
        chunks = pd.read_fwf(source, colspecs=[(0,11),(12,23),(25,50),(51,55),(76,82),(83,89),(90,96)],
                             names=["ra","dec","name","type","z","cite","zcite"], header=None,
                             dtype=str, chunksize=200000)
    else:
        chunks = pd.read_csv(source, dtype=str, chunksize=200000)
    output.parent.mkdir(parents=True,exist_ok=True)
    tmp = None
    n = 0
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent,delete=False) as f:
            tmp = Path(f.name)
        pd.DataFrame(columns=COLUMNS).to_csv(tmp,index=False)
        for data in chunks:
            data.columns = data.columns.str.strip().str.lower()
            data = data.fillna("")
            required = {"ra","dec"} | {"milliquas":{"name","type","z","cite","zcite"},
                "sdss":{"specobjid","class","z","zwarning"}, "wise":{"source_id"}}[catalogue]
            if not required <= set(data):
                raise ValueError(f"{catalogue} needs columns {sorted(required)}; missing {sorted(required-set(data))}")
            ra, dec = [pd.to_numeric(data[k],errors="coerce") for k in ("ra","dec")]
            d = pd.DataFrame({"ra":ra,"dec":dec},index=data.index)
            if catalogue == "milliquas":
                t = data.type.str.strip().str.upper()
                z = pd.to_numeric(data.z,errors="coerce")
                confirmed = t.str[0].isin(["Q","A","K"]) & z.gt(0) & (data.cite.str.strip()!="") & (data.zcite.str.strip()!="")
                d["source_id"],d["classification"],d["redshift"],d["reference"] = data.name,t,z,data.cite+";"+data.zcite
                d["evidence"] = np.where(confirmed,"confirmed","ambiguous")
            elif catalogue == "sdss":
                t = data["class"].str.strip().str.upper()
                z = pd.to_numeric(data.z,errors="coerce")
                warning = pd.to_numeric(data.zwarning,errors="coerce")
                bpt = pd.to_numeric(data.get("bptclass",pd.Series("",index=data.index)),errors="coerce")
                # Good SDSS spectroscopic QSO or high-quality MPA-JHU BPT AGN (not LINER/composite).
                confirmed = warning.eq(0) & z.gt(0) & (t.eq("QSO") | bpt.eq(4))
                evidence = t.eq("QSO") | bpt.isin([3,4,5])
                d["source_id"],d["classification"],d["redshift"],d["reference"] = data.specobjid,t+";BPT="+bpt.astype(str),z,"SDSS spectroscopy"
                d["evidence"] = np.where(confirmed,"confirmed","ambiguous")
                d = d.loc[evidence]
            else:
                # Input must be the preselected Assef et al. R90 AGN catalog,
                # NOT the full AllWISE source catalog.
                d["source_id"],d["classification"],d["redshift"],d["reference"] = data.source_id,"WISE_R90",np.nan,"Assef et al. 2018 R90"
                d["evidence"] = "wise_candidate"
            d = d.loc[valid_positions(d.ra,d.dec) & d.source_id.astype(str).str.strip().ne("")]
            n += len(d)
            d.reindex(columns=COLUMNS).to_csv(tmp,mode="a",header=False,index=False)
        if not n:
            raise ValueError("No valid evidence rows; inspect input")
        tmp.replace(output)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return n

def match_index(candidates,path,prefix,radius_arcsec,check_time=None,allow_empty=False):
    out = candidates.copy()
    defaults = {"match":False,"status":"not_configured" if path is None else "no_evidence_match",
                "source_id":"","sep_arcsec":np.nan,"classification":"","redshift":np.nan,
                "reference":"","n_matches":0,"n_qualifying_matches":0}
    for key,val in defaults.items():
        out[f"{prefix}_{key}"] = val
    if path is None or out.empty:
        return out
    path = checked_index(path,allow_empty=allow_empty)
    ra, dec = [pd.to_numeric(out[k],errors="coerce").to_numpy(float) for k in ("ra","dec")]
    valid = valid_positions(ra,dec)
    out.loc[~valid,prefix+"_status"] = "invalid_candidate_coordinates"
    if not valid.any():
        return out
    sky = SkyCoord(ra[valid]*u.deg,dec[valid]*u.deg)
    indices = out.index[valid]
    best,counts,qualified = {},{},{}
    for d in pd.read_csv(path, chunksize=200000,dtype={"source_id":str},keep_default_na=False):
        if check_time:
            check_time()
        if not set(d.evidence) <= EVIDENCE or (prefix=="wise_agn" and set(d.evidence)-{"wise_candidate"}) or (prefix!="wise_agn" and "wise_candidate" in set(d.evidence)):
            raise ValueError(f"Unexpected evidence type in {path}")
        a,b = [pd.to_numeric(d[k],errors="coerce").to_numpy(float) for k in ("ra","dec")]
        good = valid_positions(a,b)
        if not good.any():
            continue
        part = d.loc[good].reset_index(drop=True)
        i,j,sep,_ = search_around_sky(sky,SkyCoord(a[good]*u.deg,b[good]*u.deg),radius_arcsec*u.arcsec,storekdtree=False)
        for left,right,dist in zip(i,j,sep.arcsec):
            idx = indices[left]
            row = part.iloc[right]
            qualifies = row.evidence == ("wise_candidate" if prefix=="wise_agn" else "confirmed")
            counts[idx] = counts.get(idx,0)+1
            qualified[idx] = qualified.get(idx,0)+int(qualifies)
            key = (not qualifies,float(dist),str(row.source_id))
            if idx not in best or key < best[idx][0]:
                best[idx] = (key,row)
    for idx,(key,row) in best.items():
        qualifies = not key[0]
        vals = {"match":qualifies,"status":"wise_agn_candidate" if qualifies and prefix=="wise_agn" else
                "spectroscopic_agn_veto" if qualifies else "ambiguous_agn_evidence",
                "source_id":row.source_id,"sep_arcsec":key[1],"classification":row.classification,
                "redshift":pd.to_numeric(row.redshift,errors="coerce"),"reference":row.reference,
                "n_matches":counts[idx],"n_qualifying_matches":qualified[idx]}
        for k,v in vals.items():
            out.at[idx,prefix+"_"+k]=v
    return out

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalogue",choices=["sdss","milliquas","wise"])
    p.add_argument("source")
    p.add_argument("--output",required=True)
    a=p.parse_args()
    print("Index rows:",build_index(a.catalogue,a.source,a.output))
