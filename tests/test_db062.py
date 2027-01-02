from pathlib import Path
import pandas as pd
import selector as s
import ps1_context as ps
from test_suite import config

ROOT=Path(__file__).resolve().parents[1]

def test_db_defaults_and_matching(monkeypatch):
    cfg=config()
    seen=[]
    def query(c,path,radius,timeout,*,ps1=False):
        if ps1:
            seen.append('ps1')
            return pd.DataFrame([['555',20.,0.,.99]],columns=['objid','ra','dec','ps_score'])
        sql=path.read_text()
        assert sql.count('%s')==3 and "q3c_radial_query(" in sql
        seen.append(path.stem)
        if path.stem=='desi':
            assert 'triggerdb.agngal_desi_v1_0' in sql
            return pd.DataFrame([['123',10.,0.,'GALAXY',1024,0,.2,59000],
                                 ['124',20.,0.,'GALAXY',32768,0,.1,59001]],columns=s.desi_agn.INDEX_COLUMNS)
        if path.stem=='sdss':
            assert 'catalogdb.sdss_dr20_qso_prop_v6_2_1' in sql
            return pd.DataFrame([['a',20.,0.,'ambiguous','QSO',.1,'ref'],
                                 ['b',30.,0.,'confirmed','QSO',.1,'ref']],columns=s.agn_catalogs.COLUMNS)
        assert 'catalogdb.gaia_dr3_source' in sql
        return pd.DataFrame([['123',20.,0.,1.,6.,0.,0.,1.,1.,1.]],columns=s.gaia_context.COLUMNS+['ruwe'])
    monkeypatch.setattr(s.db_catalogs,'query_rows',query)
    c=pd.DataFrame({'ra':[10.,20.,30.],'dec':[0.]*3})
    d=s.add_suite_catalogs(s.add_desi_context(c,cfg,ROOT),cfg,ROOT)
    assert seen==['desi','sdss','gaia','ps1']
    assert d.desi_agn_match.tolist()==[True,False,False]
    assert d.wise_agn_match.tolist()==[False,True,False]
    assert d.sdss_agn_match.tolist()==[False,False,True]
    assert d.gaia_stellar_evidence.tolist()==d.ps1_pointlike.tolist()==[False,True,False]
    sql=ps.spatial_query({ps.STACK:['objID','raStack','decStack','primaryDetection'],ps.PSC:['objid','ps_score']})
    assert 'triggerdb.ps1_stack_object' in sql and 'triggerdb.ps1_psc' in sql
