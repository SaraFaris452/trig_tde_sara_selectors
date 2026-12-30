"""v0.5.0 science regressions, using synthetic spectra and photometry only."""
from datetime import datetime, timezone
from pathlib import Path
from copy import deepcopy
import json

import numpy as np
import pandas as pd
import pytest
import yaml
from astropy.table import Table
from astropy.io import fits
import selector as s
import desi_agn as desi
from test_selector import ASOF, lightcurve, named_target

ROOT = Path(__file__).resolve().parents[1]


def new_config():
    cfg = s.read_config(ROOT / "tests/config_v050.yaml")
    cfg["context"]["desi_agn_file"] = None
    cfg["context"]["desi_agn_required"] = False
    return cfg


def vac_row(tid, ra, bits=0, spectype="GALAXY", zwarn=0):
    return dict(TARGETID=tid, TARGET_RA=ra, TARGET_DEC=0., SPECTYPE=spectype,
        AGN_MASKBITS=bits, ZWARN=zwarn, Z=.1, MEAN_MJD=59000.)


def fake_index(tmp_path, rows):
    data = Table(rows=rows)
    path = tmp_path / "vac.fits"
    fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU(data)]).writeto(path)
    target = tmp_path / "desi.csv"
    stats = desi.build_index(path, target, chunk_size=2)
    return target, stats


def test_vac_index_and_any_qualifying_match(tmp_path):
    tid = 39627761282713036
    p, stats = fake_index(tmp_path, [
        vac_row(1, 10.),  # ordinary galaxy, not an AGN
        vac_row(tid, 20.00015, 1 << 10),  # Seyfert, 0.54 arcsec
        vac_row(3, 20., (1 << 0) | (1 << 11)),  # closer composite evidence
        vac_row(4, 30., 0, "QSO"),
        vac_row(5, 40., 1 << 15),  # WISE-only
        vac_row(6, 50., 1 << 10, zwarn=4),  # warning
        vac_row(7, 60., 1 << 12),  # broad-line-only
        vac_row(8, 359.99995, 1 << 1),  # wrap around zero
    ])
    assert stats["source_rows"] == 8 and stats["index_rows"] == 7
    candidates = pd.DataFrame({"ra":[10.,20.,30.,40.,50.,60.,.00005], "dec":[0.]*7})
    result = desi.match_index(candidates, p, chunk_size=2)
    assert result.desi_agn_match.tolist() == [False,True,True,False,False,False,True]
    assert result.loc[0,"desi_agn_status"] == "no_agn_evidence_match"
    assert result.loc[1,"desi_agn_targetid"] == str(tid)
    assert result.loc[1,"desi_agn_n_matches"] == 2
    assert result.loc[1,"desi_agn_n_veto_matches"] == 1
    assert "BPT_ANY_SY" in result.loc[1,"desi_agn_flags"]
    assert result.loc[1,"desi_agn_sep_arcsec"] == pytest.approx(.54)
    assert result.loc[3,"desi_agn_status"] == "ambiguous_or_low_quality_agn_evidence"
    assert result.loc[6,"desi_agn_sep_arcsec"] == pytest.approx(.36)


def test_desi_veto_precedes_ml_and_agn_flag_remains_separate(tmp_path, monkeypatch):
    p, _ = fake_index(tmp_path, [vac_row(100, 10., 1 << 10)])
    config = new_config()
    config["context"]["desi_agn_file"] = str(p)
    config["context"]["desi_agn_required"] = True
    c = named_target(ra=10.)
    c = s.add_desi_context(c, config, tmp_path)
    assert c.desi_agn_match.iloc[0]
    assert "DESI spectroscopic AGN" in ";".join(s.context_reasons(c.iloc[0], config))
    def forbidden(*args, **kwargs):
        pytest.fail("DESI-vetoed candidate reached ML HTTP lookup")
    monkeypatch.setattr(s.requests, "get", forbidden)
    s.check_all_candidate_ml(c, s.Runtime(config,tmp_path/"cache"), ASOF)
    review = s.evaluate(c, lightcurve(), config, ASOF)[0]
    assert not review.selected.iloc[0]
    assert "DESI spectroscopic AGN" in review.reasons.iloc[0]
    assert "REJECTED" in review.selection_reason.iloc[0]


def test_missing_required_index_fails_before_discovery(tmp_path, monkeypatch):
    config = new_config()
    config["context"]["desi_agn_file"] = str(tmp_path/"missing.csv")
    config["context"]["desi_agn_required"] = True
    p = tmp_path/"config.yaml"
    p.write_text(yaml.safe_dump(config))
    def forbidden(*args, **kwargs):
        pytest.fail("Discovery attempted without the required DESI index")
    monkeypatch.setattr(s, "live_data", forbidden)
    assert s.main(["--config",str(p),"--output-root",str(tmp_path/"outputs")]) == 1
    assert not (tmp_path/"outputs").exists()


def test_detection_gate_keeps_provisional_but_not_observing():
    cfg = new_config()
    data = lightcurve(ages=(.1,), rate=0)
    row = s.evaluate(named_target(), data, cfg, ASOF)[0].iloc[0]
    assert row.selected and not row.observing_eligible
    assert "significant individual detections" in row.observing_reasons
    one_night = lightcurve(ages=(.4,.1), rate=0)
    row = s.evaluate(named_target(),one_night,cfg,ASOF)[0].iloc[0]
    assert row.n_detections == 2 and row.n_nights == 1 and not row.observing_eligible
    row = s.evaluate(named_target(),lightcurve(ages=(2.,.1),rate=0),cfg,ASOF)[0].iloc[0]
    assert row.n_detections == 2 and row.n_nights == 2 and row.observing_eligible


def test_current_blue_rising_beats_peak_and_fading_remains_eligible():
    cfg = new_config()
    def lc(key, rate, plateau=False):
        parts = []
        for band, offset in (("g",0.),("r",.1)):
            data = lightcurve(band=band, ages=(5.,3.,2.,.1),rate=rate,offset=offset,key=key)
            if plateau:
                last = data.mjd.idxmax()
                prev = data.mjd.nlargest(2).index[-1]
                for col in ("mag", "magerr", "flux_ujy","fluxerr_ujy"):
                    data.loc[last,col] = data.loc[prev,col]
            parts.append(data)
        return pd.concat(parts)
    cs = pd.concat([named_target(object_key="rising",tns_name="2026rise"),
                    named_target(object_key="peak",tns_name="2026peak"),
                    named_target(object_key="fading",tns_name="2026fade")],ignore_index=True)
    phot = pd.concat([lc("rising",.12),lc("peak",.12,True),lc("fading",-.12)])
    review,_,_,_=s.evaluate(cs,phot,cfg,ASOF)
    result=review.set_index("object_key")
    assert result.loc["rising","current_phase"] == "rising_now"
    assert result.loc["peak","current_phase"] == "flat_or_near_peak"
    assert result.loc["fading","current_phase"] == "fading"
    assert result.observing_eligible.all()
    assert s.observing_top(review,cfg).object_key.tolist() == ["rising","peak","fading"]


def test_atlas_colour_only_ranking_and_long_rise():
    cfg = new_config()
    data = pd.concat([lightcurve("ATLAS","c",ages=(2.,.1),rate=.11),
                      lightcurve("ATLAS","o",ages=(2.,.1),rate=.11,offset=.3)])
    review = s.evaluate(named_target(),data,cfg,ASOF)[0].iloc[0]
    assert review.rank_colour_pair == "c-o" and review.measured_blue
    red = pd.concat([lightcurve("ATLAS","c",ages=(2.,.1),rate=.1,offset=1),
                     lightcurve("ATLAS","o",ages=(2.,.1),rate=.1)])
    assert s.evaluate(named_target(),red,cfg,ASOF)[0].selected.iloc[0]
    ages = (70.,60.,45.,30.,18.,10.,5.,2.,.1)
    long = pd.concat([lightcurve(band="g",ages=ages,rate=.05),
                      lightcurve(band="r",ages=ages,rate=.05,offset=.1)])
    row = s.evaluate(named_target(),long,cfg,ASOF)[0].iloc[0]
    assert row.long_rise_supported and row.rise_baseline_days > 60
    assert row.long_rise_bonus == pytest.approx(.08)


def test_top40_with_selection_reasons_and_no_extra_collector_columns(tmp_path):
    cfg = new_config()
    c = pd.concat([named_target(object_key=f"case{i}",tns_name=f"2026test{i}") for i in range(45)],ignore_index=True)
    data = pd.concat([lightcurve(band=band,ages=(4.,2.,.1),rate=.08,offset=off,key=f"case{i}")
        for i in range(45) for band,off in (("g",0.),("r",.1))], ignore_index=True)
    review,top,bins,colours = s.evaluate(c,data,cfg,ASOF)
    assert len(s.observing_top(review,cfg)) == 40
    validation = s.export_run(tmp_path, review, top, bins, data, colours, pd.DataFrame(), pd.DataFrame(),
        pd.DataFrame(), cfg,s.Runtime(cfg,tmp_path/"cache"),datetime.now(timezone.utc),"demo",ASOF)
    assert validation["targets"] == 40
    reasons = pd.read_csv(tmp_path/"selection_reasons.csv")
    assert len(reasons)==40 and reasons.selection_reason.str.contains("passes configured observing gates").all()
    assert reasons.current_phase.eq("rising_now").all()
    targetfile=next(tmp_path.glob("*_targets.csv"))
    targets=pd.read_csv(targetfile)
    assert "selection_reason" not in targets and "desi_agn_status" not in targets
    assert not s.validate_targets(targets)


def test_replay_applies_new_desi_veto_to_older_saved_candidates(tmp_path):
    p, _ = fake_index(tmp_path, [vac_row(100, 10., 1 << 10)])
    config = new_config()
    config["context"]["desi_agn_file"] = str(p)
    config["context"]["desi_agn_required"] = True
    config_path = tmp_path/"trial.yaml"
    config_path.write_text(yaml.safe_dump(config))
    source = tmp_path/"source"
    source.mkdir()
    candidates = pd.concat([named_target(object_key="AGN",tns_name="2026agn",ra=10.),
                            named_target(object_key="TDE",tns_name="2026tde",ra=20.)],ignore_index=True)
    phot = pd.concat([lightcurve(key=key,ages=(4.,2.,.1),rate=.1) for key in ["AGN","TDE"]],ignore_index=True)
    candidates.to_csv(source/"candidate_audit.csv",index=False)
    phot.to_csv(source/"combined_photometry.csv",index=False)
    s.atomic_text(source/"old_draft.yaml",yaml.safe_dump({"prototype":{"search_end_mjd_utc":ASOF}}))
    s.json_file(source/"validation.json",{"metadata":"old_draft.yaml","source_issues":[]})
    code=s.main(["--mode","replay","--replay-run",str(source),"--config",str(config_path),
        "--output-root",str(tmp_path/"outputs"),"--cache-dir",str(tmp_path/"cache")])
    assert code==0
    out=next((tmp_path/"outputs").iterdir())
    audit=pd.read_csv(out/"candidate_audit.csv").set_index("object_key")
    assert audit.loc["AGN","desi_agn_match"]
    assert audit.loc["AGN","final_disposition"]=="science_or_context_rejected"
    assert audit.loc["TDE","final_disposition"]=="exported"
    assert pd.read_csv(out/"selection_reasons.csv").object_key.tolist()==["TDE"]
    assert not list(out.glob("*_meta.yaml"))
