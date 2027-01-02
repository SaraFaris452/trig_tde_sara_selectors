import json
import sys
from datetime import datetime, timezone
from pathlib import Path
import yaml
import pandas as pd
import pytest
import selector as s
import selector_suite as suite
import desi_agn as desi
import agn_catalogs as agn
from slurm import daily
from slurm.install_daily_schedule import merge_schedule, BEGIN, END
from test_selector import named_target, lightcurve, ASOF

ROOT=Path(s.__file__).parent


def test_wise_multirow_both_sources_and_tuning(tmp_path):
    cfg=s.read_config(ROOT/"config.yaml")
    src=tmp_path/"d.csv"
    rows=[["10",10.,0.,"GALAXY",1<<11,0,.4,59000],
          ["11",10.0002,0.,"GALAXY",1<<15,0,.4,59000],
          ["12",20.,0.,"GALAXY",1<<15,0,.4,59000],
          ["13",30.,0.,"QSO",1<<15,0,.4,59000]]
    pd.DataFrame(rows,columns=desi.INDEX_COLUMNS).to_csv(src,index=False)
    wise=tmp_path/"w.csv"
    pd.DataFrame([["r90",20.,0.,"wise_candidate","WISE_R90",.2,"R90"],
                  ["r91",40.,0.,"wise_candidate","WISE_R90",.2,"R90"]],columns=agn.COLUMNS).to_csv(wise,index=False)
    cfg["context"].update(desi_agn_db_sql=None,desi_agn_file=str(src),
                         sdss_agn_db_sql=None,wise_agn_file=str(wise))
    raw=pd.DataFrame({"ra":[10.,20.,30.,40.,50.],"dec":[0.]*5})
    df=s.add_suite_catalogs(s.add_desi_context(raw,cfg,tmp_path),cfg,tmp_path,defer_review=True)
    assert df.desi_agn_match.tolist()==[False, False, True, False, False]
    assert df.wise_agn_match.tolist()==[True,True,True,True,False]
    assert df.wise_agn_source_id.iloc[0]=="11" and df.desi_agn_targetid.iloc[0]=="10"
    assert df.wise_agn_n_matches.tolist()==[1,2,1,1,0]
    row=named_target()
    base=s.evaluate(row,lightcurve(),cfg,ASOF)[0]
    row["wise_agn_match"]=True
    match=s.evaluate(row,lightcurve(),cfg,ASOF)[0]
    assert match.selected.all() and match.combined_score.iloc[0]==pytest.approx(base.combined_score.iloc[0]-.1)
    cfg["profiles"]["atat"]["wise_penalty"]=.04
    for profile in suite.PROFILES:
        def rank(df): return suite.rerank(df,profile,cfg,s.ranked_provisional,s.truth)
        y=rank(match)
        assert y.combined_score.iloc[0]==pytest.approx(rank(base).combined_score.iloc[0]-(.04 if profile=="atat" else .1))
        assert y.selection_reason.iloc[0].count("WISE penalty")==1


def test_one_atlas_pool_of_twenty(tmp_path,monkeypatch):
    cfg=s.read_config(ROOT/"config.yaml")
    assert cfg["atlas"]["top_n"]==cfg["atlas"]["max_pending_checks"]==20
    assert set(yaml.safe_load((ROOT/"slurm/collector_stanza.yaml").read_text()))==set(suite.PROFILES.values())
    c=pd.DataFrame(dict(object_key=str(i),ra=10.+i,dec=0.) for i in range(45))
    calls=[]
    class Fake:
        def __init__(self,state_path,**kwargs): self.path=state_path
        def submit(self,key,*args):
            calls.append(key)
            self.path.write_text("{}")
            return dict(task_url="stub/"+key)
    monkeypatch.setattr(s,"AtlasClient",Fake)
    monkeypatch.setenv("ATLAS_TOKEN","test")
    rt=s.Runtime(cfg,tmp_path)
    _,states=s.atlas_histories(c,c,rt,ASOF,submit=True,collect=False)
    assert calls==list(map(str,range(20))) and len(states)==20


@pytest.mark.parametrize("month,offset",[(1,7),(7,6)])
def test_utc_window(month,offset):
    def stamp(hour,minute): return datetime(2027,month,8,hour+offset,minute,tzinfo=timezone.utc)
    assert daily.deadline(stamp(10,29)) is None
    assert daily.deadline(stamp(10,30))==stamp(11,45).timestamp()
    assert daily.deadline(stamp(11,15))==stamp(11,45).timestamp()
    assert daily.deadline(stamp(11,45)) is None
    assert daily.deadline(stamp(12,0)) is None


def test_replaces_only_managed_entry():
    old="11 0 * * * echo other\n"+BEGIN+"\n0 11 * * * trig_tde_sara\n"+END+"\n"
    block=(ROOT/"slurm/slurm_daily.scrontab").read_text()
    new=merge_schedule(old,block)
    assert new.startswith("11 0 * * * echo other\n") and new.count("30 10 * * *")==1
    assert "0 11 * * *" not in new and merge_schedule(new,block)==new
    with pytest.raises(ValueError):
        merge_schedule(old+"0 11 * * * trig_tde_sara\n",block)
