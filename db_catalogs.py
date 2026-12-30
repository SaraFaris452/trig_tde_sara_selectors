"""Read-only Q3C cone searches. Bind RA, Dec and radius in degrees."""
import time
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
import desi_agn
import agn_catalogs

BATCH_SIZE = 8
MAX_ROWS = 1_000_000


def plan_nodes(plan):
    yield plan
    for child in plan.get("Plans", []):
        yield from plan_nodes(child)


def run_cones(cur, query, rows, label, timeout, verbose=False):
    """Each UNION branch has a constant centre. Probe each new batch shape."""
    checked=set()
    data=set()
    columns=None
    started=time.monotonic()
    positions=list(dict.fromkeys(rows))
    batch_size=BATCH_SIZE
    start=0
    if not positions:
        cur.execute("SELECT * FROM (" + query + ") AS empty WHERE false",
                    (0.,0.,1./3600),prepare=False)
        return pd.DataFrame(columns=[c.name for c in cur.description])
    while start < len(positions):
        if time.monotonic()-started >= timeout:
            raise ValueError(f"{label} exceeded {timeout}s across batches after {start} positions")
        batch=positions[start:start+batch_size]
        params=tuple(x for pos in batch for x in pos)
        statement=" UNION ALL ".join(["("+query+")"]*len(batch))
        if len(batch) not in checked:
            cur.execute("EXPLAIN (FORMAT JSON) "+statement,params,prepare=False)
            nodes=list(plan_nodes(cur.fetchone()[0][0]["Plan"]))
            scans={n.get("Relation Name","unknown") for n in nodes if n["Node Type"]=="Seq Scan"}
            indexes={n["Index Name"] for n in nodes if "Index Name" in n}
            if scans or not indexes:
                if len(batch)>1:
                    batch_size=1
                    continue
                raise ValueError(f"{label} lookup skipped: no safe indexed plan. Sequential scans: {sorted(scans)}")
            checked.add(len(batch))
            if verbose:
                print(f"{label}: {len(batch)} position(s), indexes {sorted(indexes)}",flush=True)
        cur.execute(statement,params,prepare=False)
        columns=[c.name for c in cur.description]
        result=cur.fetchmany(MAX_ROWS+1)
        if len(result)>MAX_ROWS:
            raise ValueError(f"{label} result exceeded row limit")
        data.update(result)
        if len(data)>MAX_ROWS:
            raise ValueError(f"{label} result exceeded row limit")
        start+=len(batch)
    if verbose:
        print(f"{label} OK, {len(data)} unique rows in {time.monotonic()-started:.2f}s",flush=True)
    return pd.DataFrame(sorted(data,key=str),columns=columns)


def query_rows(candidates, query_file, radius, timeout=60, *, ps1=False):
    try:
        import psycopg
    except ImportError:
        raise ValueError("Install requirements-db.txt to use SDSS database queries") from None
    query = "" if ps1 else Path(query_file).read_text().strip()
    label="PS1 Stack + PSC" if ps1 else Path(query_file).stem.upper()
    verbose=os.getenv("TDE_CHECK_CATALOGS")=="1"
    if verbose:
        print("Checking",label,flush=True)
    if not ps1 and (not query or query.count("%s") != 3):
        raise ValueError("Expected three bound cone parameters. Update the sql directory.")
    rows = []
    for row in candidates[["ra","dec"]].to_dict("records"):
        ra, dec = (pd.to_numeric(row[k],errors="coerce") for k in ("ra","dec"))
        if desi_agn.valid_positions(ra,dec):
            rows.append((float(ra),float(dec),float(radius)/3600.))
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
                return run_cones(cur,query,rows,label,timeout,verbose)
    except psycopg.Error as exc:
        reason = getattr(exc.diag,"message_primary",None) or type(exc).__name__
        raise ValueError(f"{label} database error ({type(exc).__name__}): {reason}") from None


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
