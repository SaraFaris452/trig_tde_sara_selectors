"""PS1 primary stack neighbours and PSC scores. All evidence is review-only."""
import json
import re
import numpy as np
import pandas as pd
from astropy.coordinates import SkyCoord, search_around_sky
import astropy.units as u
from desi_agn import valid_positions

FIELDS = ("ps1_status","ps1_objid","ps1_sep_arcsec","ps1_n_matches",
          "ps1_ps_score","ps1_pointlike","ps1_neighbours")
STACK = "ps1_stack_object"
PSC = "ps1_psc"

def spatial_query(columns):
    """Resolve the wiki field names against visible PostgreSQL columns."""
    def field(table, name, optional=False):
        found = [c for c in columns.get(table, []) if c.lower().replace("_","")==name]
        if optional and not found:
            return None
        if len(found)!=1 or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",found[0]):
            raise ValueError(f"Check triggerdb.{table} column mapping for {name} in inspect_sdss6db.sql")
        alias = "s" if table==STACK else "p"
        return f'{alias}."{found[0]}"'
    ra,dec,oid = [field(STACK,n) for n in ("rastack","decstack","objid")]
    pid,score = [field(PSC,n) for n in ("objid","psscore")]
    primary = field(STACK,"primarydetection",True)
    where = f"WHERE {primary}::text IN ('1','t','true')" if primary else ""
    return f"""
    WITH targets AS (
      SELECT * FROM jsonb_to_recordset(%s::jsonb)
        AS t(ra double precision, dec double precision, radius_deg double precision)
    )
    SELECT DISTINCT {oid}::text AS objid, {ra} AS ra, {dec} AS dec, {score} AS ps_score
    FROM targets t JOIN triggerdb.ps1_stack_object s
      ON q3c_join(t.ra,t.dec,{ra},{dec},t.radius_deg)
    LEFT JOIN triggerdb.ps1_psc p ON {pid}={oid}
    {where}
    LIMIT 1000001
    """

def match_rows(candidates,rows,radius,threshold,status=None):
    out=candidates.copy()
    defaults=[status or "no_stack_match","",np.nan,0,np.nan,False,"[]"]
    for key,value in zip(FIELDS,defaults):
        out[key]=value
    if status or out.empty:
        return out
    if not {"objid","ra","dec","ps_score"} <= set(rows):
        raise ValueError("PS1 needs objid,ra,dec,ps_score")
    ra,dec=[pd.to_numeric(out[k],errors="coerce").to_numpy(float) for k in ("ra","dec")]
    ok=valid_positions(ra,dec)
    out.loc[~ok,"ps1_status"]="invalid_candidate_coordinates"
    if rows.empty or not ok.any():
        return out
    d=rows.copy()
    if "primaryDetection" in d:
        d=d[d.primaryDetection.astype(str).str.lower().isin(["t","1","true"])].copy()
    d["objid"]=d.objid.astype("string").str.strip()
    for k in ("ra","dec","ps_score"):
        d[k]=pd.to_numeric(d[k],errors="coerce").astype(float)
    d=d[valid_positions(d.ra,d.dec) & d.objid.notna() & d.objid.ne("")].drop_duplicates().reset_index(drop=True)
    if d.empty:
        return out
    targets=SkyCoord(ra[ok]*u.deg,dec[ok]*u.deg)
    stack=SkyCoord(d.ra.to_numpy()*u.deg,d.dec.to_numpy()*u.deg)
    left,right,dist,_=search_around_sky(targets,stack,radius*u.arcsec)
    groups={}
    indices=out.index[ok]
    for i,j,sep in zip(left,right,dist.arcsec):
        r=d.iloc[j]
        score=float(r.ps_score) if 0<=r.ps_score<=1 else None
        groups.setdefault(indices[i],[]).append(dict(objid=str(r.objid),ra=float(r.ra),dec=float(r.dec),
                                                     sep_arcsec=float(sep),ps_score=score))
    for idx,group in groups.items():
        group.sort(key=lambda x:(x["sep_arcsec"],x["objid"]))
        nearest=group[0]
        scores={x["ps_score"] for x in group if x["objid"]==nearest["objid"] and x["ps_score"] is not None}
        score=next(iter(scores)) if len(scores)==1 else None
        state="stack_and_psc" if score is not None else "conflicting_psc" if scores else "stack_without_score"
        values=[state,nearest["objid"],nearest["sep_arcsec"],len({x["objid"] for x in group}),
                score if score is not None else np.nan,score is not None and score>=threshold,
                json.dumps(group,allow_nan=False)]
        for key,value in zip(FIELDS,values):
            out.at[idx,key]=value
    return out

def add(candidates,config,root,runtime,resolve_path,query_rows):
    ctx=config["context"]
    radius,threshold=ctx["ps1_radius_arcsec"],ctx["ps1_pointlike_threshold"]
    path=ctx["ps1_file"]
    source="local" if path else "sdss6db" if ctx["ps1_enabled"] else "disabled"
    status=None
    rows=None
    if not ctx["ps1_enabled"]:
        status="disabled"
    elif path:
        rows=pd.read_csv(resolve_path(path,root),dtype={"objid":str})
    elif getattr(runtime,"offline_ps1",False):
        source="offline"
        if set(FIELDS)<=set(candidates):
            result=candidates.copy()
            for k in ("ps1_sep_arcsec","ps1_ps_score","ps1_n_matches"):
                result[k]=pd.to_numeric(result[k],errors="coerce")
            result["ps1_pointlike"]=result.ps1_ps_score.ge(threshold)
            if runtime:
                runtime.events.append({"stage":"PS1","source":"saved evidence","radius_recomputed":False})
            return result
        status="offline_no_saved_ps1"
    elif not candidates.empty:
        try:
            rows=query_rows(candidates,None,radius,ctx["db_query_timeout_seconds"],ps1=True)
        except ValueError as exc:
            if runtime is None:
                raise
            runtime.issue("PS1",str(exc))
            status="query_failed"
    result=match_rows(candidates,rows,radius,threshold,status)
    if runtime:
        runtime.events.append({"stage":"PS1","source":source,"radius_arcsec":radius,
            "status_counts":{str(k):int(v) for k,v in result.ps1_status.value_counts().items()}})
    return result
