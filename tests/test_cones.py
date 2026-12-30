from types import SimpleNamespace
import pytest
from db_catalogs import run_cones

class Cursor:
    description=[SimpleNamespace(name="oid")]
    def __init__(self,bad=0):
        self.bad=bad
        self.runs=[]
        self.plans=[]
    def execute(self,sql,params,prepare):
        assert prepare is False
        assert len(params)==sql.count("%s")
        self.n=len(params)//3
        if sql.startswith("EXPLAIN"):
            self.plans.append(self.n)
        else:
            self.runs.append(self.n)
    def fetchone(self):
        plan={"Node Type":"Bitmap Index Scan","Index Name":"gaia_q3c_idx"}
        if self.bad and self.n>=self.bad:
            plan={"Node Type":"Seq Scan","Relation Name":"gaia_dr3_source"}
        return ([{"Plan":{"Node Type":"Limit","Plans":[plan]}}],)
    def fetchmany(self,n):
        return [("repeated",)]

def test_cones():
    rows=[(float(i),0.,1/3600) for i in range(17)]
    c=Cursor()
    out=run_cones(c,"SELECT %s,%s,%s",rows+[rows[0]],"Gaia",60)
    assert c.runs==[8,8,1] and c.plans==[8,1]
    assert out.oid.tolist()==["repeated"]
    c=Cursor(2)
    run_cones(c,"SELECT %s,%s,%s",rows[:2],"Gaia",60)
    assert c.runs==[1,1] and c.plans==[2,1]
    c=Cursor(1)
    with pytest.raises(ValueError,match="gaia_dr3_source"):
        run_cones(c,"SELECT %s,%s,%s",rows[:2],"Gaia",60)
    assert c.runs==[]

def test_empty():
    c=Cursor()
    assert run_cones(c,"SELECT %s,%s,%s",[],"Gaia",60).columns.tolist()==["oid"]
