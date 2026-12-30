# DESI DR1 AGN screening — prepare before deploying v0.5.0

The daily selector now requires a local, compact DESI DR1 AGN-evidence index.
Do **not** upload the multi-gigabyte FITS file, index, API credentials or nightly
outputs to GitHub. Only upload the updated project code, including
`desi_agn.py`, `selector.py` and `config.yaml`. Your friend's original
`desi_agngal_crossmatch.py` is useful for interactive inspection but is not
required by this update; the new batch matcher uses the existing astropy
dependency instead of fitsio.

## 1. Obtain the actual catalog (one time)

The Python script and its README are not the data. You need the DESI DR1
AGN/Galaxy Classification VAC v1.0 FITS file. The official listing is:

- https://data.desi.lbl.gov/public/dr1/vac/dr1/agngal/v1.0/
- Data model, flag definitions, and citation guidance:
  https://data.desi.lbl.gov/doc/releases/dr1/vac/agngal/

The official file was renamed from the earlier AGN/QSO name to
`desi_agngal.fits`. Use the actual downloaded filename (your friend's copy
may use a different name). Use the uncompressed FITS for memory mapping.
Allow sufficient local disk space for the full FITS; the generated index is
much smaller than keeping all spectral/line-measurement columns.

## 2. Build the compact index locally (Mac Terminal)

After uploading the new code to GitHub and updating your **Mac** checkout
(or using the extracted release), use your existing environment. No API
tokens, Lasair or ATLAS jobs are required.

```bash
cd ~/trig_tde_sara
git pull --ff-only
mkdir -p ~/TDE_private
chmod 700 ~/TDE_private

# Replace this path with the actual file on your Mac.
.venv/bin/python desi_agn.py "/path/to/desi_agngal.fits" \
  --output "$HOME/TDE_private/desi_dr1_agn_index.csv"

chmod 600 ~/TDE_private/desi_dr1_agn_index.csv
ls -lh ~/TDE_private/desi_dr1_agn_index.csv
```

The builder prints the input row count, kept AGN-evidence rows and flag
counts. It reads HDU1 in chunks; no emission-line HDU is loaded. It retains
rows with any positive AGN_MASKBITS or QSO SPECTYPE. Ordinary galaxies with
no AGN evidence are not put in the index. All surveys and repeat spectra
are considered; quality and specific veto flags are applied at match time.
Rebuilding is not necessary when changing the vetted flag list. Do not
substitute an empty or placeholder CSV.

## 3. Transfer the index to Utah before pulling the new code

In the Mac terminal, not inside SSH:

```bash
scp "$HOME/TDE_private/desi_dr1_agn_index.csv" \
  u6080952@granite1.chpc.utah.edu:~/TDE_private/
```

In the Utah terminal (after SSH):

```bash
chmod 600 ~/TDE_private/desi_dr1_agn_index.csv
ls -lh ~/TDE_private/desi_dr1_agn_index.csv
```

If your catalog is already accessible to you on CHPC, you can instead run
the builder there in a suitable interactive/batch allocation and put the
index at the same private path. Avoid a large catalog conversion on a login
node. The v0.5.0 shipped configuration requires this file and stops if it
is missing or malformed; otherwise an absent catalog could silently allow
AGN contaminants. Deploy only after the real index is present.

## 4. Exact veto policy

The pipeline first performs cheap broker/TNS discovery, deduplicates the
candidate positions, and crossmatches all canonical coordinates against
the compact local index **before ML and new history/ATLAS retrieval**.
It uses a spherical 1 arcsec radius and matches all spectra in that radius,
not just the closest. A good-quality spectrum with any of these indications
is an automatic rejection when `cuts.include_agn: false`:

- DESI Redrock QSO (SPECTYPE=QSO or RR), Mg II broad-line afterburner,
  QuasarNet QSO flags (QN, QN_BGS, QN_ELG, QN_VAR_WISE).
- At least one BPT Seyfert diagnostic (BPT_ANY_SY).
- Other optical AGN emission-line diagnostic or UV AGN diagnostic
  (OPT_OTHER_AGN, UV).

Good quality means ZWARN=0 by default. The configurable
`context.desi_agn_allowed_zwarn` can be expanded after checking flagged
spectra. A closer ordinary/ambiguous match does not override a qualifying
AGN farther inside the radius. The aggressive AGN_ANY flag also includes
less-specific evidence; it is **not** the default veto. BPT_ANY_AGN alone
can include LINER/composite systems, WISE_ANY_AGN is photometric, and
BROAD_LINE alone is not uniquely persistent AGN emission. These cases
(and nonzero ZWARN) are flagged for manual review, not discarded solely
for this reason. This choice is deliberately conservative to avoid some
false rejections, and may retain weak/obscured AGNs. Change only after
reviewing your DESI spectra. If you prefer completeness over purity of
the AGN veto, adding AGN_ANY to `desi_agn_veto_bits` is more aggressive.

Every matched candidate has `desi_agn_status`, `desi_agn_match`, count
of matches and qualifying matches, nearest qualifying (or ambiguous)
separation, TARGETID, SPECTYPE, raw mask, decoded flags, ZWARN, redshift,
mean spectral MJD and Legacy Survey spectrum link in candidate_audit.csv.
No match means no matching AGN evidence in this index, **not** that DESI
has proven an inactive host. The VAC is not complete over the sky; TDEs
can also occur in active galaxies. A separate AGN-flare selector can use
the audited evidence and a brightness/excess-over-baseline requirement
without weakening this selector's policy.

The 40-minute selector and 45-minute Slurm budgets do not change.
Actual index performance should be checked on the first Utah run.
