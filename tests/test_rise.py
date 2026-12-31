import json
import math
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
    assert a["new_bonus"]>0 and a["early_bonus"]==0 and a["limit_bonus"]>0
    assert score(e,phase="fading")["rate_bonus_available"]==0
    assert score(e,agn=.8)["agn_penalty"]>0
    assert score(e,n=5)["early_bonus"]==0
    assert score(e,age=5)["age_penalty"]==0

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


def nightly(points):
    rows = [dict(mjd=t,band=b,flux_ujy=f,fluxerr_ujy=e,quality_bad=False,
                 is_limit_only=False,quality=1.,survey="ZTF",reference_id="a",
                 origin_object_id="X",photometry_kind="difference")
            for t,b,f,e in points]
    return suite.nightly_features(pd.DataFrame(rows),CFG,100)


def test_weighted_colour_same_night_and_duplicate():
    p = [(98.1,'g',10,1),(98.2,'g',20,2),(98.3,'r',10,1)]
    pairs,_ = nightly(p+[p[0]])
    assert pairs[0]["colour"] == pytest.approx(-2.5*math.log10(1.2))
    assert not nightly([(98.9,'g',10,1),(99.1,'r',9,1)])[0]


def test_recent_phase_and_sparse_bonus():
    pairs,ev=nightly([(96,'g',10,1),(99,'g',20,1),(99.1,'r',12,1)])
    assert ev["nightly_phase"]=="rising_now"
    e = dict(evidence([96,99]),**ev,has_colour=bool(pairs))
    assert score(e)["early_bonus"]>0
    assert score(dict(e,first_seen=60))["early_bonus"]==0
    assert score(dict(e,n10=5))["early_bonus"]==0
    assert score(e,phase="flat_or_near_peak")["early_bonus"]==0
    _,f=nightly([(93,'g',10,1),(96,'g',30,1),(99,'g',20,1)])
    assert f["nightly_phase"]=="fading"


def test_colour_sign_and_age():
    def blue(v,err=.1,age=1):
        return suite.nightly_scores(dict(rank_colour_age_days=age,rank_colour_value=v,
            rank_colour_error=err),dict(rise_z=0),"insufficient")[0]
    assert blue(-.2)>blue(-.1)>.5>blue(.1)
    assert blue(-.2)>blue(-.2,.3) and blue(-.2)>blue(-.2,age=10)


def test_nightly_colour_across_fields_counts_each_exposure_once():
    def visit(band, t, flux, err, ref, label):
        return s._row("TNS:x","ZTF","native",band,t,flux=flux,err=err,
                      reference_id=ref,measurement_id=label,origin_id="x")
    first = visit("g",98.1,42,6.4,"A","g1")
    second = visit("g",98.2,49,6.1,"B","g2")
    copy = dict(second,broker="other",reference_id="",mjd=98.200001)
    red = visit("r",98.12,44,6.4,"C","r1")
    unpaired = visit("g",99.5,39,6,"A","g3")
    pairs, _ = suite.nightly_features(pd.DataFrame([first, second, copy, red, unpaired]), CFG, 100)
    mean = (42/6.4**2 + 49/6.1**2)/(1/6.4**2 + 1/6.1**2)
    assert len(pairs)==1
    assert pairs[0]["colour"] == pytest.approx(-2.5*math.log10(mean/44))
    assert s.colour_evidence(pairs,CFG,100)["colour_state"] == "uncertain"


def test_defer_colour_rejection_and_recompute_after_enrichment():
    from test_selector import named_target, ASOF, lightcurve
    c = named_target()
    raw = pd.concat([lightcurve(band="g",offset=1.,ages=(2.,1.)),
                     lightcurve(band="r",ages=(2.,1.))],ignore_index=True)
    cache = {}
    def review(data, preliminary):
        return s.evaluate(c,data,CFG,ASOF,_feature_cache=cache,
                          preliminary=preliminary)[0].iloc[0]
    assert "confidently red" not in review(raw,True).reasons
    assert "confidently red" in review(raw,False).reasons
    extra = pd.concat([lightcurve(band="g",offset=-.25,ages=(.1,)),
                       lightcurve(band="r",ages=(.1,))],ignore_index=True)
    extra["broker"] = "TNS"
    result = review(pd.concat([raw,extra],ignore_index=True),False)
    assert "confidently red" not in result.reasons
    assert result.rank_colour_value == pytest.approx(-.25)
