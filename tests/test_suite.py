from pathlib import Path
import json
import pandas as pd
import numpy as np
import pytest
import yaml
import selector as s
import selector_suite as suite
import agn_catalogs as agn
import db_catalogs
from test_selector import named_target, ASOF, lightcurve

ROOT = Path(__file__).resolve().parents[1]
def config():
    return s.read_config(ROOT/"config.yaml")
def model(family,probs,native="ZTF:object",stale=False,version="1.0"):
    return [dict(classifier_name=f"lc_classifier_{family}_forced_phot",classifier_version=version,
                 class_name=k,probability=v,native_key=native,cache_stale=stale) for k,v in probs.items()]
def assessment(records):
    return s.ml_assessment({"ml_probabilities":json.dumps(records)},config())
def test_consensus():
    a=model("ATAT",{"AGN":.3,"QSO":.45,"TDE":.25})
    b=model("BHRF",{"AGN":.75,"TDE":.25})
    assert assessment(a+b)["ml_veto"]
    assert not assessment(a)["ml_veto"]
    assert "agn" in assessment(a)["ml_consensus_flags"]
    assert not assessment(a+model("BHRF",{"AGN":.95,"TDE":.05},native="LSST:other"))["ml_veto"]
    assert not assessment(a+model("BHRF",{"AGN":.8,"TDE":.2},stale=True))["ml_veto"]
    assert not assessment(a+model("BHRF",{"AGN":.8,"TDE":.1}))["ml_veto"]
    assert not assessment(a+model("BHRF",{"AGN":.8,"TDE":.2})+model("BHRF",{"AGN":.1,"TDE":.9},version="2.0"))["ml_veto"]
    assert not assessment(a+model("BHRF",{"AGN":.8,"TDE":.2})+[dict(b[0],probability=.9)])["ml_veto"]
    assert assessment(model("ATAT",{"CV":.4,"RRL":.3,"TDE":.3})+model("BHRF",{"Star":.7,"TDE":.3}))["ml_veto"]
    assert not assessment(model("ATAT",{"SN":.95,"TDE":.05})+model("BHRF",{"SN":.95,"TDE":.05}))["ml_veto"]
def test_no_conditionals_or_stamp():
    a=model("ATAT",{"QSO":.9,"TDE":.1})
    b=model("BHRF",{"QSO":.9,"TDE":.1})
    branch=[dict(x,classifier_name=x["classifier_name"]+"_stochastic") for x in b]
    assert not assessment(a+branch)["ml_veto"]
    assert not assessment(a+[dict(x,classifier_name="stamp_classifier") for x in b])["ml_veto"]
def test_catalog_evidence(tmp_path):
    raw=tmp_path/"sdss.csv"; index=tmp_path/"index.csv"
    pd.DataFrame({"specobjid":[1,2,3,4,5],"ra":[10.,10.00015,20.,30.,40.],"dec":[0]*5,
                  "class":["GALAXY","QSO","QSO","GALAXY","GALAXY"],"z":[.2]*5,
                  "zwarning":[0,0,4,0,0],"bptclass":[3,-1,-1,4,1]}).to_csv(raw,index=False)
    assert agn.build_index("sdss",raw,index)==4
    cand=pd.DataFrame({"ra":[10.,20.,30.,40.],"dec":[0.]*4})
    result=agn.match_index(cand,index,"sdss_agn",1.)
    assert result.sdss_agn_match.tolist()==[True,False,True,False]
    assert result.sdss_agn_source_id.iloc[0]=="2"
    assert result.sdss_agn_n_matches.iloc[0]==2
    assert "SDSS spectroscopic AGN" in s.context_reasons({**named_target().iloc[0].to_dict(),"sdss_agn_match":True},config())
def test_milliquas_and_wise(tmp_path):
    raw=tmp_path/"mq.csv"; index=tmp_path/"mq_idx.csv"
    pd.DataFrame({"name":["a","b","c"],"ra":[10,20,30],"dec":[0,0,0],"type":["Q","N","Q"],"z":[.1,.2,.3],
                  "cite":["a","b","c"],"zcite":["a","b",""]}).to_csv(raw,index=False)
    agn.build_index("milliquas",raw,index)
    cand=pd.DataFrame({"ra":[10.,20.,30.],"dec":[0.]*3})
    assert agn.match_index(cand,index,"milliquas_agn",1.).milliquas_agn_match.tolist()==[True,False,False]
    pd.DataFrame({"source_id":["wise"],"ra":[10.0003],"dec":[0.]}).to_csv(raw,index=False)
    agn.build_index("wise",raw,index)
    assert agn.match_index(cand,index,"wise_agn",2.).wise_agn_match.tolist()==[True,False,False]
def test_tns_and_declination():
    row=named_target().iloc[0].to_dict()
    assert "TNS spectroscopically classified TDE" in s.context_reasons({**row,"tns_type":"TDE-H"},config())
    assert "TNS spectroscopically classified TDE" not in s.context_reasons({**row,"tns_type":""},config())
    assert "declination outside configured programme" in s.context_reasons({**row,"dec":-30.},config())
def test_profile_scores_and_cap():
    cfg=config()
    c,p,_,_=s.demo_data(cfg,ASOF)
    review=s.evaluate(c,p,cfg,ASOF)[0]
    good=review[review.observing_eligible].iloc[0].name
    review.loc[good,"ml_atat_tde_probability"]=.8
    review.loc[good,"ml_bhrf_tde_probability"]=.2
    review.loc[good,"wise_agn_match"]=True
    outputs={k:suite.rerank(review,k,cfg,s.ranked_provisional,s.truth) for k in suite.PROFILES}
    base=outputs["physical"].loc[good,"combined_score"]
    assert outputs["atat"].loc[good,"combined_score"]==pytest.approx(base+.08)
    assert outputs["bhrf"].loc[good,"combined_score"]==pytest.approx(base+.02)
    assert outputs["wise"].loc[good,"combined_score"]==pytest.approx(base-.1)
    assert all(o.selected.equals(review.selected) and o.ranking_tier.equals(review.ranking_tier) for o in outputs.values())
    row=outputs["physical"].loc[good]
    many=pd.DataFrame([row.to_dict()|{"object_key":str(i)} for i in range(60)])
    assert len(s.observing_top(many,cfg))==50
def test_demo_outputs(tmp_path):
    assert s.main(["--mode","demo","--output-root",str(tmp_path/"out"),"--cache-dir",str(tmp_path/"cache")])==0
    runids=set()
    schemas=[]
    for name in suite.PROFILES.values():
        run=next((tmp_path/"out"/name).iterdir())
        runids.add(run.name)
        meta=yaml.safe_load(next(run.glob("*_draft.yaml")).read_text())
        assert not list(run.glob("*_meta.yaml"))
        assert meta["selector_run"]["selector"]==name
        df=pd.read_csv(run/meta["selector_run"]["datafile"])
        assert not s.validate_targets(df)
        assert len(df)<=50
        schemas.append(df.columns.tolist())
    assert len(runids)==1 and all(x==schemas[0] for x in schemas)
def test_database_adapter_no_hits_and_evidence(tmp_path,monkeypatch):
    c=pd.DataFrame({"ra":[10.],"dec":[0.]})
    q=tmp_path/"verified.sql"
    q.write_text("test")
    monkeypatch.setattr(db_catalogs,"query_rows",lambda *a: pd.DataFrame(columns=s.desi_agn.INDEX_COLUMNS))
    assert db_catalogs.match(c,"desi_agn",q,1.,config()).desi_agn_match.tolist()==[False]
    monkeypatch.setattr(db_catalogs,"query_rows",lambda *a: pd.DataFrame([[123,10.,0.,"QSO",2,0,.3,59000]],columns=s.desi_agn.INDEX_COLUMNS))
    assert db_catalogs.match(c,"desi_agn",q,1.,config()).desi_agn_match.tolist()==[True]
    monkeypatch.setattr(db_catalogs,"query_rows",lambda *a: pd.DataFrame(columns=agn.COLUMNS))
    assert db_catalogs.match(c,"sdss_agn",q,1.,config()).sdss_agn_match.tolist()==[False]
def test_full_publication_mock(tmp_path,monkeypatch):
    cfg=config()
    cfg["selector"]["repo"]="https://github.com/SaraFaris452/test"
    cfg["suite"]["footprint_confirmed"]=True
    cfg["observing"]["ir_policy_confirmed"]=True
    cfg["atlas"]["enabled"]=False
    cfg["ml"]["enabled"]=False
    path=tmp_path/"desi.csv"
    pd.DataFrame([[123,0.,0.,"QSO",2,0,.3,59000]],columns=s.desi_agn.INDEX_COLUMNS).to_csv(path,index=False)
    cfg["context"]["desi_agn_file"]=str(path)
    cfg["context"].update(sdss_agn_db_sql=None,gaia_db_sql=None,desi_agn_db_sql=None)
    for prefix in ("sdss_agn","milliquas_agn","wise_agn"):
        path=tmp_path/(prefix+".csv")
        pd.DataFrame([["123",0.,0.,"wise_candidate" if prefix=="wise_agn" else "confirmed","QSO",.2,"test"]],columns=agn.COLUMNS).to_csv(path,index=False)
        cfg["context"][prefix+"_file"]=str(path)
    path=tmp_path/"gaia.csv"
    pd.DataFrame([["123",0.,0.,1.,10.,0.,0.,1.,1.,1.]],columns=s.gaia_context.COLUMNS+["ruwe"]).to_csv(path,index=False)
    cfg["context"]["gaia_file"]=str(path)
    path=tmp_path/"ps1.csv"
    pd.DataFrame([["9",0.,0.,.2]],columns=["objid","ra","dec","ps_score"]).to_csv(path,index=False)
    cfg["context"]["ps1_file"]=str(path)
    cfgpath=tmp_path/"config.yaml"
    cfgpath.write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(s,"live_data",lambda c,r,rt,t: s.demo_data(c,t))
    out=tmp_path/"collector"
    for name in suite.PROFILES.values():
        (out/name).mkdir(parents=True)
    args=["--config",str(cfgpath),"--mode","live","--output-root",str(out),"--cache-dir",str(tmp_path/"cache"),"--suite-work-root",str(tmp_path/"work"),"--publish"]
    assert s.main(args)==0
    for name in suite.PROFILES.values():
        run=next((out/name).iterdir())
        meta=next(run.glob("*_meta.yaml"))
        assert not list(run.glob("*_draft.yaml"))
        result=json.loads((run/"validation.json").read_text())
        assert result["collector_marker_written"] and result["publication_checks_passed"]
        assert result["metadata"]==meta.name


def test_gaia_flags_only():
    c=pd.DataFrame({"ra":[10.,20.,30.],"dec":[0.]*3})
    rows=pd.DataFrame([["123",10.,0.,1.,10.,0.,0.,1.,1.,1.],
                       ["124",20.,0.,0.,0.,.1,.1,1.,1.,1.]],
                       columns=s.gaia_context.COLUMNS+["ruwe"])
    d=s.gaia_context.match_rows(c,rows)
    assert d.gaia_match.tolist()==[True,True,False]
    assert d.gaia_stellar_evidence.tolist()==[True,False,False]
    row=named_target().iloc[0].to_dict()
    assert s.context_reasons({**row,**d.iloc[0].to_dict()},config())==s.context_reasons({**row,"ra":10.,"dec":0.},config())
