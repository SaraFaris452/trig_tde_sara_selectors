from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import pytest
import selector as s

ROOT = Path(s.__file__).parent

@pytest.mark.parametrize("fail", [True, False])
def test_final_union(monkeypatch, fail):
    cfg = s.read_config(ROOT / "config.yaml")
    calls, issues = [], []
    runtime = SimpleNamespace(events=[], issue=lambda *args: issues.append(args))
    def query(targets, path, radius, timeout, **kwargs):
        calls.append((path, set(targets.object_key)))
        if kwargs.get("ps1"):
            return pd.DataFrame([["1", 10., 0., .97]], columns=["objid","ra","dec","ps_score"])
        if fail:
            raise ValueError("GAIA exceeded 60s across batches")
        return pd.DataFrame([["2",10.,0.,1.,9.,0.,0.,1.,1.,1.]],
                            columns=s.gaia_context.COLUMNS + ["ruwe"])
    monkeypatch.setattr(s.db_catalogs, "query_rows", query)
    df = pd.DataFrame(dict(object_key=f"t{i:04}",ra=10+i/100,dec=0.,
        selected=True, observing_eligible=i!=52, ranking_tier=1, rank_state="ready",
        colour_margin=0., latest_mjd=60000., rise_score=.4, colour_score=.5,
        long_rise_bonus=0., ml_atat_tde_probability=float(i in (50,52)),
        ml_bhrf_tde_probability=float(i==51), review_flags="prior",
        selection_reason="test") for i in range(1500))
    result = s.shortlist_context(df, cfg, ROOT, runtime)
    assert len(calls)==2 and calls[0][1]==calls[1][1]==set(df.object_key[:52])
    assert result.gaia_status.iloc[52:].eq("not_requested").all()
    assert result.ps1_status.iloc[52:].eq("not_requested").all()
    assert "PS1_pointlike_review" in result.review_flags.iloc[0]
    assert "prior" in result.review_flags.iloc[0]
    if fail:
        assert issues and result.gaia_status.iloc[:52].eq("query_failed").all()
        assert "Gaia_query_failed" in result.review_flags.iloc[0]
    else:
        assert not issues and "Gaia_significant_astrometry_review" in result.review_flags.iloc[0]
        assert result.gaia_status.iloc[1]=="no_gaia_match"
    for profile in s.selector_suite.PROFILES:
        def keys(frame):
            ranked=s.selector_suite.rerank(frame,profile,cfg,s.ranked_provisional,s.truth)
            return s.observing_top(ranked,cfg).object_key.tolist()
        assert keys(df)==keys(result)
