# Mac
Use the existing local Python environment, or create one if needed:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-review.txt
```
For the new suite, configuration and output layout see README.md.
Download outputs using the SCP instructions in UTAH_SETUP.md.
Do not commit catalogs, credentials or outputs. For real catalog coverage,
see CATALOG_SETUP.md (the SDSS and DESI tables may already be accessible via
sdss6db, so no need to transfer the large FITS now).
