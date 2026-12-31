from pathlib import Path
import shutil
import pandas as pd
import pytest
import yaml
import selector as s
import selector_suite as suite

ROOT = Path(__file__).resolve().parents[1]


def test_profile_snapshot(tmp_path):
    cfg = s.read_config(ROOT/"config.yaml")
    assert set(cfg["profiles"]) == {"physical","wise","atat","bhrf","rise"}
    cfg["profiles"]["bhrf"]["tde_bonus"] = .25
    snapshot = tmp_path/"config_used.yaml"
    snapshot.write_text(yaml.safe_dump(cfg))
    assert s.read_config(snapshot) == cfg


@pytest.mark.parametrize("bad", ["", "colour_weight: .8\nrise_weight: .5",
    "rise_weight: .5\ncolour_weight: .5\ncolour_weight: .5",
    "rise_weight: .5\ncolour_weight: .5\nwrong_key: 1",None])
def test_invalid_profile(tmp_path,bad):
    shutil.copytree(ROOT/"profiles",tmp_path/"profiles")
    f = tmp_path/"profiles/physical/config.yaml"
    if bad is None:
        f.unlink()
    else:
        f.write_text(bad)
    with pytest.raises(ValueError,match="physical"):
        suite.load_profiles(tmp_path/"profiles")


def test_independent_weights(tmp_path):
    shutil.copytree(ROOT/"profiles",tmp_path/"profiles")
    cfg = s.read_config(ROOT/"config.yaml")
    review = pd.DataFrame([dict(object_key="a",selected=True,rank_state="measured_features",
        ranking_tier=1,colour_score=.9,rise_score=.1,colour_margin=.2,latest_mjd=61000.,
        long_rise_bonus=0.,ml_atat_tde_probability=.4,ml_bhrf_tde_probability=.7,
        selection_reason="test",wise_agn_match=True,rate_bonus_available=.2)])
    def scores():
        return {name:suite.rerank(review,name,cfg,s.ranked_provisional,s.truth).combined_score.iloc[0]
                for name in suite.PROFILES}
    base = scores()
    for name in suite.PROFILES:
        dest = tmp_path/"profiles"/name/"config.yaml"
        original = dest.read_text()
        dest.write_text(yaml.safe_dump(dict(yaml.safe_load(original),colour_weight=.7,rise_weight=.3)))
        cfg["profiles"] = suite.load_profiles(tmp_path/"profiles")
        result = scores()
        assert {k for k in result if result[k]!=base[k]} == {name}
        dest.write_text(original)


def test_rate_window_independent():
    cfg=s.read_config(ROOT/"config.yaml")
    raw=pd.DataFrame([dict(mjd=t, flux_ujy=f, fluxerr_ujy=.1, survey="ZTF", band="r",
        series_id="s", reference_id="1", origin_object_id="z", quality_bad=False,
        quality=1., photometry_kind="difference", is_limit_only=False,
        limmag=float("nan"), upper_limit_sigma=5.) for t,f in [(75,5),(90,10),(95,15),(99,20)]])
    before=suite.rise_evidence(raw,cfg,100)
    cfg["profiles"]["rise"]["rise_rate"]["window_days"]=30
    after=suite.rise_evidence(raw,cfg,100)
    assert before["rate_fit_detections"]==0 and after["rate_fit_detections"]==4
    for field in ("near_high","prior_limit","prior_variability","earliest_detection_mjd"):
        assert before[field]==after[field]
