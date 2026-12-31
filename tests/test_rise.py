import json
from pathlib import Path
import pandas as pd
import pytest
import selector as s
import selector_suite as suite

CFG = s.read_config(Path(s.__file__).resolve().parent/"config.yaml")

def evidence(times, bands=None, flux=None, limit=False):
    rows = [dict(mjd=t, flux_ujy=f, fluxerr_ujy=.15, survey="LSST", band=band,
                 series_id="i", reference_id="1", origin_object_id="a",
                 quality_bad=False, quality=1., photometry_kind="difference",
                 is_limit_only=False, limmag=float("nan"), upper_limit_sigma=5.)
            for t,band,f in zip(times, bands or ["i"]*len(times),
                               flux or [10+2*(t-94) for t in times])]
    if limit:
        rows.append(dict(rows[0], mjd=92, flux_ujy=float("nan"), is_limit_only=True, limmag=23.))
    return suite.rise_evidence(pd.DataFrame(rows), CFG, 100)

def score(ev, n=4, age=1, agn=0., phase="rising_now"):
    return suite.ranking_adjustments(ev,{},phase,n,3,age,
        {"ml_model_evidence":json.dumps({"a":{"agn":agn}})},CFG,100,s.number)

def test_rise_profile():
    e=evidence([94,95,95.5,99],limit=True)
    a=score(e)
    assert a["rate_bonus_available"]>0 and a["rate_fit_nights"]==3
    assert a["early_bonus"]>0 and a["limit_bonus"]>0
    assert score(e,phase="fading")["rate_bonus_available"]==0
    assert score(e,agn=.8)["agn_penalty"]>0
    assert score(e,n=5)["early_bonus"]==0
    assert score(e,age=5)["age_penalty"]>0

@pytest.mark.parametrize("times,bands", [
    ([94,96,99],None),([94,94.5,99,99.5],None),([94,95,96,99],"iizz"),
    ([94,95,95,99],None),([94,95,96,96.5],None)])
def test_rate_evidence_gate(times,bands):
    assert score(evidence(times,bands,limit=True))["rate_bonus_available"]==0

def test_recent_turnover():
    e=evidence([94,95,96,99],flux=[10,15,22,16])
    assert e["rate_recent_fade"] and not score(e)["rate_bonus_available"]

def test_prior_reversals():
    e=evidence([20,30,40,50,60,97,99],flux=[10,20,10,20,10,16,17])
    assert score(e)["variability_penalty"]>0
