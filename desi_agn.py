#!/usr/bin/env python3
"""DESI DR1 agngal v1.0: build a compact, local AGN-evidence index and batch match.

The input VAC contains ordinary galaxies as well as AGNs. Never interpret a
positional match to an ordinary DESI spectrum as an AGN classification.
Source: https://data.desi.lbl.gov/doc/releases/dr1/vac/agngal/
"""
from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd
from astropy.io import fits
from astropy.coordinates import SkyCoord, search_around_sky
import astropy.units as u

# AGN_MASKBITS definitions from the official DR1 v1.0 data model; these are
# bit positions, not numeric mask values. QN_NEW_RR alone is not an AGN class.
AGN_BITS = {
    "AGN_ANY": 0, "RR": 1, "MGII": 2, "QN": 3, "QN_NEW_RR": 4,
    "QN_BGS": 5, "QN_ELG": 6, "QN_VAR_WISE": 7, "BPT_ANY_SY": 10,
    "BPT_ANY_AGN": 11, "BROAD_LINE": 12, "OPT_OTHER_AGN": 13,
    "UV": 14, "WISE_ANY_AGN": 15,
}
# A deliberately spectroscopic, conservative veto. Composite/LINER, WISE-only
# and broad-line-only candidates are audited, not automatically vetoed.
DEFAULT_VETO_BITS = [
    "RR", "MGII", "QN", "QN_BGS", "QN_ELG", "QN_VAR_WISE",
    "BPT_ANY_SY", "OPT_OTHER_AGN", "UV",
]
INDEX_COLUMNS = ["TARGETID", "TARGET_RA", "TARGET_DEC", "SPECTYPE",
                 "AGN_MASKBITS", "ZWARN", "Z", "MEAN_MJD"]
CHUNK_SIZE = 200_000


def decode_flags(value):
    if value < 0:
        return ""
    return ";".join(name for name, position in AGN_BITS.items() if value & (1 << position))


def valid_positions(ra, dec):
    return np.isfinite(ra) & np.isfinite(dec) & (ra >= 0) & (ra < 360) & (dec >= -90) & (dec <= 90)


def clean_types(values):
    return np.char.upper(np.char.strip(np.asarray(values).astype(str)))


def build_index(fits_path, output, *, chunk_size=CHUNK_SIZE):
    """Write only rows with an AGN indicator or QSO SPECTYPE, atomically.

    All surveys and repeat spectra are considered. Selection by quality or
    bitmask policy happens at match time, so changes never require rebuilding
    the index. The source FITS is read in bounded chunks; no API calls.
    """
    if not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError("chunk_size must be positive")
    fits_path = Path(fits_path).expanduser().resolve()
    output = Path(output).expanduser().resolve()
    if fits_path == output:
        raise ValueError("Output must be separate from the input FITS catalog")
    if output.suffix.lower() != ".csv":
        raise ValueError("The compact index must end in .csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    count, kept, bad_positions = 0, 0, 0
    flags = Counter()
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(prefix=output.name + ".", suffix=".tmp", dir=output.parent, delete=False) as handle:
            tmp = Path(handle.name)
        pd.DataFrame(columns=INDEX_COLUMNS).to_csv(tmp, index=False)
        # Use an uncompressed FITS for the large VAC to preserve memory mapping.
        with fits.open(fits_path, memmap=True, character_as_bytes=True) as hdus:
            table = hdus[1].data
            missing = set(INDEX_COLUMNS) - set(table.names)
            if missing:
                raise ValueError("Expected DESI DR1 agngal HDU1 columns missing: " + ", ".join(sorted(missing)))
            for start in range(0, len(table), chunk_size):
                block = table[start:start+chunk_size]
                ra = np.asarray(block["TARGET_RA"], dtype=float)
                dec = np.asarray(block["TARGET_DEC"], dtype=float)
                masks = np.asarray(block["AGN_MASKBITS"], dtype=np.int64)
                spectype = clean_types(block["SPECTYPE"])
                indicators = (masks > 0) | (spectype == "QSO")
                good = valid_positions(ra, dec)
                keep = indicators & good
                count += len(block)
                bad_positions += int((indicators & ~good).sum())
                if not keep.any():
                    continue
                data = pd.DataFrame({
                    "TARGETID": np.asarray(block["TARGETID"], dtype=np.int64)[keep],
                    "TARGET_RA": ra[keep], "TARGET_DEC": dec[keep],
                    "SPECTYPE": spectype[keep], "AGN_MASKBITS": masks[keep],
                    "ZWARN": np.asarray(block["ZWARN"], dtype=np.int64)[keep],
                    "Z": np.asarray(block["Z"], dtype=float)[keep],
                    "MEAN_MJD": np.asarray(block["MEAN_MJD"], dtype=float)[keep],
                })
                kept += len(data)
                for name, position in AGN_BITS.items():
                    flags[name] += int(((masks[keep] >= 0) & ((masks[keep] & (1 << position)) != 0)).sum())
                data.to_csv(tmp, mode="a", header=False, index=False)
        if not kept:
            raise ValueError("No AGN/QSO evidence rows found; verify this is the DESI DR1 agngal VAC")
        tmp.replace(output)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return {"source_rows": count, "index_rows": kept, "invalid_position_rows": bad_positions,
            "flag_counts": dict(flags), "output": str(output)}


def checked_index(path, allow_empty=False):
    path = Path(path).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"DESI AGN index not found: {path}. Build/copy it before running; see README.md.")
    try:
        header = pd.read_csv(path, nrows=1)
    except pd.errors.EmptyDataError as exc:
        raise ValueError("DESI AGN index is empty") from exc
    missing = set(INDEX_COLUMNS) - set(header.columns)
    if missing:
        raise ValueError("Invalid DESI AGN index; missing: " + ", ".join(sorted(missing)))
    if header.empty and not allow_empty:
        raise ValueError("DESI AGN index contains no data rows")
    return path


def match_index(candidates, path, *, radius_arcsec=1., veto_bits=DEFAULT_VETO_BITS,
                allowed_zwarn=(0,), include_qso=True, chunk_size=CHUNK_SIZE,
                check_time=None, allow_empty=False):
    """Match all AGN-evidence rows in chunks; ANY qualifying match is a veto.

    The nearest qualifying AGN is recorded, or the nearest non-veto evidence
    row. An absence of matches is not proof that the host is non-AGN or lacks
    a DESI spectrum. Never reject a non-AGN merely for having a DESI spectrum.
    """
    path = checked_index(path, allow_empty=allow_empty)
    if not np.isfinite(radius_arcsec) or not 0 < radius_arcsec <= 10:
        raise ValueError("DESI match radius must be positive and <=10 arcsec")
    if not set(veto_bits) <= set(AGN_BITS):
        raise ValueError("Unknown DESI AGN veto bit(s)")
    veto_mask = sum(1 << AGN_BITS[bit] for bit in set(veto_bits))
    result = candidates.copy()
    defaults = {
        "desi_wise_count": 0, "desi_wise_targetid": "", "desi_wise_sep_arcsec": np.nan,
        "desi_agn_match": False, "desi_agn_status": "no_agn_evidence_match",
        "desi_agn_n_matches": 0, "desi_agn_n_veto_matches": 0,
        "desi_agn_sep_arcsec": np.nan, "desi_agn_targetid": "",
        "desi_agn_spectype": "", "desi_agn_maskbits": "",
        "desi_agn_flags": "", "desi_agn_zwarn": "",
        "desi_agn_z": np.nan, "desi_agn_mean_mjd": np.nan,
        "desi_agn_spectrum_url": "", "desi_agn_veto_detail": "",
    }
    for key, value in defaults.items():
        result[key] = value
    if result.empty:
        return result
    ras = pd.to_numeric(result["ra"], errors="coerce").to_numpy(float)
    decs = pd.to_numeric(result["dec"], errors="coerce").to_numpy(float)
    valid = valid_positions(ras, decs)
    result.loc[~valid, "desi_agn_status"] = "invalid_candidate_coordinates"
    valid_indices = np.flatnonzero(valid)
    if not len(valid_indices):
        return result
    target = SkyCoord(ras[valid] * u.deg, decs[valid] * u.deg)
    matches = [[] for _ in range(len(target))]
    seen = 0
    for chunk in pd.read_csv(path, usecols=INDEX_COLUMNS, chunksize=chunk_size,
                             dtype={"TARGETID": str, "SPECTYPE": str, "AGN_MASKBITS": "int64", "ZWARN": "int64"}):
        if check_time is not None:
            check_time()
        seen += len(chunk)
        if not len(chunk):
            continue
        ra = chunk["TARGET_RA"].to_numpy(float)
        dec = chunk["TARGET_DEC"].to_numpy(float)
        good = valid_positions(ra, dec)
        part = chunk.loc[good].reset_index(drop=True)
        if part.empty:
            continue
        sky = SkyCoord(ra[good] * u.deg, dec[good] * u.deg)
        it, ic, sep, _ = search_around_sky(target, sky, radius_arcsec * u.arcsec,
                                            storekdtree=False)
        for i, j, distance in zip(it, ic, sep.arcsec):
            row = part.iloc[j]
            mask = int(row["AGN_MASKBITS"])
            spectype = str(row["SPECTYPE"]).strip().upper()
            if mask <= 0 and spectype != "QSO":
                # Protect against an accidentally unfiltered index.
                continue
            quality = int(row["ZWARN"]) in allowed_zwarn
            evidence = [name for name in veto_bits if mask >= 0 and mask & (1 << AGN_BITS[name])]
            if include_qso and spectype == "QSO":
                evidence.append("SPECTYPE=QSO")
            veto = quality and bool(evidence)
            matches[int(i)].append((veto, float(distance), row.to_dict(), ";".join(evidence)))
    if not seen and not allow_empty:
        raise ValueError("DESI AGN index contains no data rows")
    for i, found in enumerate(matches):
        if not found:
            continue
        # Prefer a qualifying AGN over a closer ambiguous spectrum.
        veto, distance, row, detail = min(found, key=lambda m: (not m[0], m[1], str(m[2]["TARGETID"])))
        idx = result.index[valid_indices[i]]
        # A different nearby row can supply the IR evidence. Do not change
        # the selected spectroscopic counterpart or veto for this reason.
        ir_rows = [item for item in found if int(item[2]["AGN_MASKBITS"]) > 0
                   and int(item[2]["AGN_MASKBITS"]) & (1 << AGN_BITS["WISE_ANY_AGN"])]
        if ir_rows:
            _, ir_dist, ir, _ = min(ir_rows, key=lambda m: (m[1],str(m[2]["TARGETID"])))
            result.at[idx,"desi_wise_count"] = len(ir_rows)
            result.at[idx,"desi_wise_targetid"] = str(ir["TARGETID"])
            result.at[idx,"desi_wise_sep_arcsec"] = ir_dist
        tid = str(row["TARGETID"])
        mask = int(row["AGN_MASKBITS"])
        values = {
            "desi_agn_match": bool(veto),
            "desi_agn_status": "spectroscopic_agn_veto" if veto else "ambiguous_or_low_quality_agn_evidence",
            "desi_agn_n_matches": len(found),
            "desi_agn_n_veto_matches": sum(m[0] for m in found),
            "desi_agn_sep_arcsec": distance, "desi_agn_targetid": tid,
            "desi_agn_spectype": str(row["SPECTYPE"]), "desi_agn_maskbits": str(mask),
            "desi_agn_flags": decode_flags(mask), "desi_agn_zwarn": str(int(row["ZWARN"])),
            "desi_agn_z": float(row["Z"]), "desi_agn_mean_mjd": float(row["MEAN_MJD"]),
            "desi_agn_spectrum_url": "https://www.legacysurvey.org/viewer/desi-spectrum/dr1/targetid" + tid,
            "desi_agn_veto_detail": detail if veto else "",
        }
        for column, value in values.items():
            result.at[idx, column] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fits_file", help="DESI DR1 agngal v1.0 FITS file (HDU1)")
    parser.add_argument("--output", required=True, help="Private location for compact CSV index")
    args = parser.parse_args()
    for name, value in build_index(args.fits_file, args.output).items():
        print(f"{name}: {value}")


if __name__ == "__main__":
    main()
