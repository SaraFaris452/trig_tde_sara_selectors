import json
from pathlib import Path
import pandas as pd
import pytest
import selector as s
import ps1_context as ps
from test_suite import config, ASOF

def rows(data):
    return pd.DataFrame(data,columns=["objid","ra","dec","ps_score"])

def test_nearest_missing_and_duplicates():
    c=pd.DataFrame({"ra":[0.,10.,20.,30.],"dec":[0.]*4},index=[4,7,8,9])
    d=rows([("123456789012345678",359.99995,0,None),("b",.0002,0,1),
            ("b",.0002,0,1),("c",10.,0,.90),("d",20.001,0,.95),("e",30.,0,-999)])
    out=ps.match_rows(c,d,2,.90)
    assert out.ps1_n_matches.tolist()==[2,1,0,1]
    assert out.ps1_pointlike.tolist()==[False,True,False,False]
    assert out.ps1_status.tolist()==["stack_without_score","stack_and_psc","no_stack_match","stack_without_score"]
    assert out.at[4,"ps1_sep_arcsec"]==pytest.approx(.18)
    assert out.at[4,"ps1_objid"]=="123456789012345678"
    assert json.loads(out.at[4,"ps1_neighbours"])[1]["ps_score"]==1

def test_mapping():
    fields={ps.STACK:["objID","ra_stack","decStack","primaryDetection"],ps.PSC:["objid","ps_score"]}
    q=ps.spatial_query(fields)
    assert 'LEFT JOIN triggerdb.ps1_psc' in q and 'p."objid"=s."objID"' in q
    assert 's."primaryDetection"' in q and q.count("%s")==3 and 'q3c_radial_query' in q
    fields[ps.STACK].pop()
    assert "primaryDetection" not in ps.spatial_query(fields)
    fields[ps.PSC].pop()
    with pytest.raises(ValueError):
        ps.spatial_query(fields)

def test_live_shared_and_offline(tmp_path,monkeypatch):
    cfg=config()
    cfg["context"]["sdss_agn_file"]=None
    cfg["context"].update(sdss_agn_db_sql=None,gaia_db_sql=None,wise_from_desi=False)
    c,phot,_,_=s.demo_data(cfg,ASOF)
    c=c.head(3)
    phot=phot[phot.object_key.isin(c.object_key)]
    rt=s.Runtime(cfg,tmp_path)
    calls=[]
    def lookup(candidates,query,radius,timeout,**kwargs):
        calls.append(kwargs)
        return rows([("101",20.,30.,.98),("102",21.,30.,.01)])
    monkeypatch.setattr(s.db_catalogs,"query_rows",lookup)
    out=s.add_suite_catalogs(c,cfg,tmp_path,rt)
    assert calls==[{"ps1":True}]
    rt.offline_ps1=True
    replay=s.add_suite_catalogs(out,cfg,tmp_path,rt)
    assert len(calls)==1 and replay.ps1_objid.tolist()==["101","102",""]
    control=s.evaluate(c,phot,cfg,ASOF)[0]
    review,_,bins,_=s.evaluate(out,phot,cfg,ASOF)
    assert "PS1_pointlike_review" in review.iloc[0].review_flags
    for profile in s.selector_suite.PROFILES:
        def table(data):
            pr=s.selector_suite.rerank(data,profile,cfg,s.ranked_provisional,s.truth)
            return s.target_table(s.observing_top(pr,cfg),bins,cfg,ASOF)[0]
        pd.testing.assert_frame_equal(table(control),table(review))
    assert len(calls)==1

def test_failure_distinct(tmp_path,monkeypatch):
    cfg=config()
    cfg["context"]["sdss_agn_file"]=None
    cfg["context"].update(sdss_agn_db_sql=None,gaia_db_sql=None,wise_from_desi=False)
    rt=s.Runtime(cfg,tmp_path)
    def broken(*a,**kw):
        raise ValueError("PS1 unavailable")
    monkeypatch.setattr(s.db_catalogs,"query_rows",broken)
    out=s.add_suite_catalogs(pd.DataFrame({"ra":[0.],"dec":[0.]}),cfg,tmp_path,rt)
    assert out.ps1_status.iloc[0]=="query_failed" and rt.issues

def test_local_primary_and_conflict(tmp_path):
    cfg=config()
    cfg["context"]["sdss_agn_file"]=None
    cfg["context"].update(sdss_agn_db_sql=None,gaia_db_sql=None,wise_from_desi=False)
    p=tmp_path/"joined.csv"
    p.write_text("objid,ra,dec,ps_score,primaryDetection\n001,0,0,1,0\n002,0.0001,0,0.7,1\n002,0.0001,0,0.95,1\n")
    cfg["context"]["ps1_file"]=str(p)
    out=s.add_suite_catalogs(pd.DataFrame({"ra":[0.],"dec":[0.]}),cfg,tmp_path)
    assert out.ps1_objid.iloc[0]=="002" and not out.ps1_pointlike.iloc[0]
    assert out.ps1_status.iloc[0]=="conflicting_psc"

def test_db_binding(monkeypatch):
    import psycopg
    class Fake:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def cursor(self): return self
        def execute(self,q,params=None,prepare=False):
            if params:
                assert params[2]==pytest.approx(2/3600)
                assert 'LEFT JOIN triggerdb.ps1_psc' in q
                from types import SimpleNamespace
                self.description=[SimpleNamespace(name=k) for k in ("objid","ra","dec","ps_score")]
        def fetchone(self): return ([{"Plan":{"Node Type":"Index Scan","Index Name":"ps1_idx"}}],)
        def fetchall(self):
            return [(ps.STACK,k) for k in ("objid","rastack","decstack")]+[(ps.PSC,k) for k in ("objid","ps_score")]
        def fetchmany(self,n): return [("123",10.,0.,.99)]
    monkeypatch.setattr(psycopg,"connect",lambda **kwargs:Fake())
    table=s.db_catalogs.query_rows(pd.DataFrame({"ra":[10],"dec":[0]}),None,2,ps1=True)
    assert table.ps_score.tolist()==[.99]
