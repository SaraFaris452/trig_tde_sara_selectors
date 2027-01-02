"""Read-only Utah smoke test. No broker calls, ATLAS jobs or selector output."""
from pathlib import Path
from getpass import getpass
import os
import sys
import pandas as pd
import selector as s

def check():
    root = Path(__file__).resolve().parent
    cfg = s.read_config(root/"config.yaml")
    if not os.getenv("PGPASSWORD") and not Path(os.getenv("PGPASSFILE","~/.pgpass")).expanduser().is_file():
        if sys.stdin.isatty():
            os.environ["PGPASSWORD"] = getpass("Read-only sdss_user database password: ")
    os.environ["TDE_CHECK_CATALOGS"]="1"
    # Two example coordinates. No counterpart is required to verify access.
    targets = pd.DataFrame({"ra":[210.0,22.7113885],"dec":[30.0,6.5875989]})
    targets = s.add_desi_context(targets,cfg,root)
    out = s.add_suite_catalogs(targets,cfg,root)
    print(out[["ra","dec","desi_agn_status","sdss_agn_status","wise_agn_status","gaia_status","ps1_status"]].to_string(index=False))
    print("All five tables queried. Zero matches are possible. No selector run submitted.")

if __name__=="__main__":
    try:
        check()
    except (ValueError, OSError, KeyError) as exc:
        raise SystemExit(str(exc))
