"""Optional read-only database adapter. SQL must be supplied after schema validation.

A query accepts one bound JSON value (%s) containing candidate ra/dec and radius.
Return raw DESI INDEX_COLUMNS or normalized agn_catalogs.COLUMNS, with only
nearby rows. A query with zero matches is a successful, empty result.
"""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
import desi_agn
import agn_catalogs

def query_rows(candidates, query_file, radius, timeout=60, *, ps1=False):
    try:
        import psycopg
    except ImportError:
        raise ValueError("Install requirements-db.txt to use SDSS database queries") from None
    query = "" if ps1 else Path(query_file).read_text().strip()
    if not ps1 and (not query or query.count("%s") != 1):
        raise ValueError("Database query must have exactly one bound %s JSON parameter")
    rows = []
    for row in candidates[["ra","dec"]].to_dict("records"):
        ra, dec = (pd.to_numeric(row[k],errors="coerce") for k in ("ra","dec"))
        if desi_agn.valid_positions(ra,dec):
            rows.append({"ra":float(ra),"dec":float(dec),"radius_deg":radius/3600.})
    # Credentials are obtained by libpq environment or ~/.pgpass; never saved
    # in the suite metadata or committed to GitHub.
    try:
        with psycopg.connect(host=os.getenv("PGHOST","operations.sdss.org"),
                             dbname=os.getenv("PGDATABASE","sdss6db"),
                             user=os.getenv("PGUSER","sdss_user"),
                             connect_timeout=10, options=f"-c statement_timeout={int(timeout*1000)} -c default_transaction_read_only=on") as conn:
            with conn.cursor() as cur:
                if ps1:
                    import ps1_context
                    cur.execute("""SELECT table_name,column_name FROM information_schema.columns
                                WHERE table_schema='triggerdb' AND table_name IN ('ps1_stack_object','ps1_psc')""")
                    columns={}
                    for table,column in cur.fetchall():
                        columns.setdefault(table,[]).append(column)
                    query=ps1_context.spatial_query(columns)
                cur.execute(query,(json.dumps(rows),))
                if cur.description is None:
                    raise ValueError("Database query must return a table")
                result=cur.fetchmany(1_000_001)
                if len(result)>1_000_000:
                    raise ValueError("Unexpectedly large crossmatch result; verify SQL spatial restriction")
                return pd.DataFrame(result,columns=[c.name for c in cur.description])
    except psycopg.Error as exc:
        raise ValueError("SDSS catalog query failed ("+type(exc).__name__+"); check credentials, table schema, indexes and network access") from None

def match(candidates, prefix, query_file, radius, config, check_time=None):
    if candidates.empty:
        return candidates.copy()
    if check_time:
        check_time()
    df = query_rows(candidates,query_file,radius,config["context"]["db_query_timeout_seconds"])
    expected = desi_agn.INDEX_COLUMNS if prefix=="desi_agn" else agn_catalogs.COLUMNS
    if not set(expected)<=set(df):
        raise ValueError(f"Database query for {prefix} is missing required columns: {sorted(set(expected)-set(df))}")
    with TemporaryDirectory(prefix="tde_db_") as tmp:
        path = Path(tmp)/"matches.csv"
        df[expected].to_csv(path,index=False)
        if prefix=="desi_agn":
            ctx=config["context"]
            return desi_agn.match_index(candidates,path,radius_arcsec=radius,veto_bits=ctx["desi_agn_veto_bits"],
                    allowed_zwarn=ctx["desi_agn_allowed_zwarn"],include_qso=ctx["desi_agn_include_qso"],
                    check_time=check_time,allow_empty=True)
        return agn_catalogs.match_index(candidates,path,prefix,radius,check_time,allow_empty=True)
