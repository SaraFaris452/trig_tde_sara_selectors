#!/usr/bin/env python3
"""Open all selector ranks and their saved photometry in one local browser tab.

python3 review_tde.py --fetch 20261231T101358-0700
python3 review_tde.py ~/Downloads/TDE_20261231
Only the explicit --fetch option uses SSH. No survey or ATLAS requests.
"""
import argparse
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import shutil
import webbrowser

NAMES = ('physical','wise','atat','bhrf','rise')
STAMP = r'[0-9]{8}T[0-9]{6}[-+][0-9]{4}(?:_[0-9]+)?'
FIELDS = ('tns_name native_keys sep_arcsec host_catalogue sherlock current_phase '
          'rank_colour_pair rank_colour_value rank_colour_error rank_colour_age_days '
          'n_detections n_nights gaia_status ps1_status ps1_ps_score wise_agn_status '
          'ml_consensus_flags review_flags atlas_state').split()


def fetch(stamp, dest):
    """Fetch one shared history and all small observing lists through one connection."""
    if not re.fullmatch(STAMP, stamp):
        raise ValueError('Use the Utah timestamp from the targets log line.')
    files = {}
    for p in NAMES:
        for name in ['observing_candidates.csv','validation.json'] + (['combined_photometry.csv','config_used.yaml'] if p=='physical' else []):
            files[f'trig_tde_sara_{p}/{stamp}/{name}'] = Path(p)/name
    # These exact, strictly validated paths refer to a single test timestamp.
    command = ('cd "$HOME/TDE_selector_tests/outputs" && '
               'set --; for f in ' + ' '.join(files) +
               '; do case "$f" in trig_tde_sara_wise/*) test -d "trig_tde_sara_wise/'+stamp+'" || continue ;; esac; '
               'set -- "$@" "$f"; done; '
               'test "$#" -gt 0 && tar -czf - "$@"')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        with tempfile.TemporaryFile() as data:
            subprocess.run(['ssh','u6080952@granite1.chpc.utah.edu',command],check=True,stdout=data)
            data.seek(0)
            with tarfile.open(fileobj=data,mode='r:gz') as tf:
                for member in tf:
                    if not member.isfile() or member.name not in files:
                        raise ValueError('Unexpected file in transfer')
                    path=Path(tmp)/files[member.name]
                    path.parent.mkdir(exist_ok=True)
                    with tf.extractfile(member) as src, path.open('xb') as output:
                        shutil.copyfileobj(src,output)
        # Do not overwrite or mix previously downloaded runs.
        review(Path(tmp), stamp)
        Path(tmp).rename(dest)


def num(x):
    try:
        y=float(x)
        return y if math.isfinite(y) else None
    except (TypeError, ValueError):
        return None


def yes(x):
    return str(x).strip().lower() in ('1','true','yes')


def review(root, expected=None, profile_dirs=None):
    """Use either a downloaded folder or the separate output trees of one suite run."""
    paths = profile_dirs if profile_dirs is not None else {n: root/n for n in NAMES}
    csv.field_size_limit(max(16*1024*1024, csv.field_size_limit()))
    ranks, objects, stamps, warnings = {}, {}, set(), set()
    for name in NAMES:
        d=paths.get(name)
        if d is None or not d.exists():
            continue
        val=json.loads((d/'validation.json').read_text())
        m=re.fullmatch('trig_tde_sara_'+name+'_('+STAMP+')_(?:draft|meta)\\.yaml',val['metadata'])
        if not m:
            raise ValueError(f'Unexpected run identity for {name}')
        stamps.add(m[1])
        warnings.add(len(val.get('source_issues',[])))
        with (d/'observing_candidates.csv').open(encoding='utf-8-sig',newline='') as f:
            rows=sorted(csv.DictReader(f),key=lambda r:int(float(r['rank'])))
        ranks[name]=[r['object_key'] for r in rows]
        if len(set(ranks[name]))!=val['targets'] or len(rows)!=val['targets']:
            raise ValueError('Incomplete or duplicate list for '+name)
        for i,row in enumerate(rows,1):
            k=row['object_key']
            rec=objects.setdefault(k,dict(fields={f:row.get(f,'') for f in FIELDS},ranks={},points=[]))
            rec['ranks'][name]=[i,round(float(row['combined_score']),4)]
    if len(stamps)!=1 or expected and stamps!={expected}:
        raise ValueError('Choose one complete run containing the profile folders.')
    stamp=stamps.pop()
    want=set(NAMES)
    config=(paths['physical']/'config_used.yaml').read_text()
    if re.search(r'(?m)^  tag: [^0-9]*0[.]6[.]',config) is None and 'wise' not in ranks:
        want.remove('wise')
    if set(ranks)!=want:
        raise ValueError('Incomplete download. Missing '+', '.join(sorted(want-set(ranks))))
    cutoff=datetime.strptime(stamp[:20],'%Y%m%dT%H%M%S%z').timestamp()/86400+40587
    # A full local copy may include a more precise cutoff in its metadata.
    for meta in (paths['physical']).glob('*_'+stamp+'_*.yaml'):
        m=re.search(r'(?m)^\s*search_end_mjd_utc:\s*([0-9.]+)',meta.read_text())
        if m: cutoff=float(m[1])
    with (paths['physical']/'combined_photometry.csv').open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            o=objects.get(r['object_key'])
            if o is None or r['photometry_kind'] not in ('difference','host_subtracted') or yes(r['quality_bad']):
                continue
            t,flux,err,ql,lim,sig=map(num,(r['mjd'],r['flux_ujy'],r['fluxerr_ujy'],r['quality'],r['limmag'],r['upper_limit_sigma']))
            if t is None or t>cutoff+1/86400 or (ql is not None and ql<.5):
                continue
            if yes(r['is_limit_only']):
                if lim is None or not sig or sig<=0: continue
                flux=None
                err=10**((23.9-lim)/2.5)/sig
            if not err or err<=0: continue
            det=flux is not None and flux>=5*err
            mag=23.9-2.5*math.log10(flux if det else 5*err)
            o['points'].append([round(t,6),r['survey'],r['band'],round(mag,4),round(1.085736*err/flux,4) if det else None,
                                flux,err,r['broker']])
    for obj in objects.values(): obj['points'].sort(key=lambda p:p[0])
    data=dict(stamp=stamp,end=cutoff,lists=ranks,objects=objects,warnings=max(warnings))
    payload=json.dumps(data,separators=(',',':'),allow_nan=False).replace('<','\\u003c').replace('&','\\u0026')
    path=root/'light_curves.html'
    with tempfile.NamedTemporaryFile(mode='w',dir=root,delete=False, encoding='utf-8') as tmp:
        tmp.write(PAGE.replace('@@DATA@@',payload))
    Path(tmp.name).replace(path)
    print(stamp, {n:len(rs) for n,rs in ranks.items()},len(objects),'distinct targets.')
    return path


PAGE=r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SDSS-VI • TDE light curves</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1550px;font:16px/1.45 system-ui,sans-serif;color:#142f46;background:#f6f9fb}header{padding:18px 3%;background:#0e293d;color:white}header b{font-size:21px}#source{color:#c4d5e4;font-size:14px}
nav,.tools,#legend,#ranks{display:flex;gap:10px;align-items:center;flex-wrap:wrap}nav{padding:16px 3%}button,input,select{border:1px solid #b9cad6;background:white;padding:8px 12px;color:#15405a;border-radius:6px;font:inherit}button,select{cursor:pointer}button:hover{background:#e4f3f4}button.on{background:#036e74;color:white;border-color:#00696b}
main{display:grid;grid-template-columns:245px minmax(0,1fr);gap:22px;padding:0 3% 30px}section,aside{background:white;border:1px solid #d7e1ea;border-radius:10px;padding:16px}aside input{width:100%}#targets{max-height:72vh;overflow:auto;margin-top:10px}#targets button{text-align:left;border:0;display:block;width:100%;font-variant-numeric:tabular-nums}h1{margin:0;font-size:29px}#ranks{margin:8px 0 15px;color:#075d67;font-weight:600}
#meta,#details{font-size:15px;margin:12px 0;color:#435668;overflow-wrap:anywhere}#legend{font-size:14px}#fig svg{width:100%;display:block}#fig{margin-top:8px}#legend label{font-weight:650}small{color:#536276}#hover{font-variant-numeric:tabular-nums;font-size:14px;min-height:26px}details{margin-top:12px}summary{cursor:pointer}
@media(max-width:760px){main{grid-template-columns:1fr}#targets{max-height:130px}body{font-size:14px}nav{gap:5px}button{padding:6px}}
</style>
<header><b>SDSS-VI &nbsp; / &nbsp; TDE light curves</b><div id="source"></div></header>
<nav id="profiles"></nav><main><aside><input type="search" id="search" placeholder="TNS or survey ID" aria-label="Find object"><div id="targets"></div></aside>
<section><div class="tools"><h1 id="name"></h1><button id="prev">←</button><button id="next">→</button><span id="position"></span></div>
<div id="ranks"></div><div id="meta"></div>
<div class="tools"><select id="window" aria-label="History"><option value="20">Last 20 days</option><option value="60">Last 60 days</option><option value="0">Full saved history</option></select>
<select id="mode" aria-label="Units"><option>Magnitude</option><option>Flux</option></select><label><input id="limits" type="checkbox" checked> 5σ limits</label></div>
<div id="fig"></div><div id="hover"></div><div id="legend"></div>
<small>Individual measurements in difference or host-subtracted photometry. Circles show ZTF and other surveys, diamonds LSST, and squares ATLAS. Open triangles show 5σ limits. Hover over a point for details. Phase and color come from the saved ranking. Switch to flux to see signed low-S/N measurements.</small>
<details open><summary>Catalogs and review flags</summary><div id="details"></div></details></section></main>
<script id="data" type="application/json">@@DATA@@</script><script>
const d=JSON.parse(document.getElementById('data').textContent),$=id=>document.getElementById(id),names={physical:'Physical',wise:'WISE',atat:'ATAT',bhrf:'BHRF',rise:'Rise'},colors={g:'#008065',r:'#ba364d',i:'#334ca4',z:'#9c5215',c:'#0288c4',o:'#d16c00',u:'#7834a0',y:'#5f7133'};
let profile='physical',key=d.lists.physical[0],hide=new Set();
const fmt=(v,n=2)=>v===''||v==null||!Number.isFinite(+v)?'–':Number(v).toFixed(n),obj=k=>d.objects[k],nm=k=>obj(k).fields.tns_name||k;
function btn(el,label,fn,on){let b=document.createElement('button');b.textContent=label;b.onclick=fn;if(on)b.className='on';el.append(b);return b}
$('source').textContent='Utah '+d.stamp+'   /   '+Object.keys(d.objects).length+' distinct targets   /   '+d.warnings+' input warnings in validation.json';
function list(){
 const t=$('targets');t.replaceChildren();const q=$('search').value.toLowerCase();
 d.lists[profile].forEach((k,i)=>{if((nm(k)+' '+obj(k).fields.native_keys).toLowerCase().includes(q))btn(t,(i+1)+'.  '+nm(k),()=>choose(k),k===key)});
}
function choose(k){
 key=k;hide.clear();$('profiles').replaceChildren();
 for(const p in d.lists)btn($('profiles'),names[p]+' ('+d.lists[p].length+')',()=>{profile=p;$('search').value='';choose(d.lists[p][0])},p===profile);
 list();$('targets').querySelector('.on')?.scrollIntoView({block:'nearest'});
 if(!key){$('name').textContent='No exported targets';for(const id of ['fig','meta','legend','ranks','details','position','hover'])$(id).replaceChildren();return}
 const o=obj(k),f=o.fields;$('name').textContent=nm(k);$('position').textContent='Rank '+o.ranks[profile][0]+'   /   score '+fmt(o.ranks[profile][1],3);
 $('ranks').textContent=Object.keys(d.lists).map(p=>names[p]+' '+(o.ranks[p]?.[0]||'–')).join('   ·   ');
 $('meta').textContent=[f.current_phase.replaceAll('_',' '),f.rank_colour_pair?f.rank_colour_pair+' = '+fmt(f.rank_colour_value)+' ± '+fmt(f.rank_colour_error)+' ('+fmt(f.rank_colour_age_days,1)+' d old)':'No color',f.n_detections+' detections on '+f.n_nights+' nights',f.sherlock+' offset '+fmt(f.sep_arcsec,3)+'″'].join('   /   ');
 $('details').textContent=[f.native_keys,'Host '+f.host_catalogue,'Gaia '+f.gaia_status,'PS1 '+f.ps1_status+' (score '+fmt(f.ps1_ps_score)+')','WISE '+f.wise_agn_status,'ATLAS '+f.atlas_state,f.ml_consensus_flags,f.review_flags].filter(Boolean).join('   /   ');
 $('legend').replaceChildren();
 for(const b of [...new Set(o.points.map(p=>p[2]))].sort()){
 let l=document.createElement('label'),c=document.createElement('input');c.type='checkbox';c.checked=true;c.onchange=()=>{if(c.checked)hide.delete(b);else hide.add(b);plot()};l.append(c,document.createTextNode(' '+b));l.style.color=colors[b]||'#455667';$('legend').append(l)}
 plot()
}
function step(i){const a=d.lists[profile];if(a.length)choose(a[(a.indexOf(key)+i+a.length)%a.length])}
$('prev').onclick=()=>step(-1);$('next').onclick=()=>step(1);$('search').oninput=list;
for(const id of ['mode','window','limits'])$(id).onchange=plot;
document.onkeydown=e=>{if(['INPUT','SELECT'].includes(e.target.tagName))return;if(e.key==='ArrowRight')step(1);if(e.key==='ArrowLeft')step(-1)};
function plot(){
 if(!key)return;
 const mag=$('mode').value==='Magnitude',n=+$('window').value,end=d.end,a=obj(key).points.filter(p=>!hide.has(p[2])&&(!n||p[0]>=end-n)&&(mag?($('limits').checked||p[4]!=null):p[5]!=null));
 $('limits').disabled=!mag;$('hover').textContent='';const g=$('fig');g.replaceChildren();
 if(!a.length){g.textContent='No measurements in this view. Try full saved history.';return}
 const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 920 410');g.append(s);
 function el(tag,attrs,txt){let q=document.createElementNS(s.namespaceURI,tag);for(let k in attrs)q.setAttribute(k,attrs[k]);if(txt!=null)q.textContent=txt;s.append(q);return q}
 const x0=n?end-n:Math.min(end-1,a[0][0]),x1=end,Y=p=>p[mag?3:5],E=p=>p[mag?4:6]||0;
 let lo=Infinity,hi=-Infinity;for(let p of a){lo=Math.min(lo,Y(p)-E(p));hi=Math.max(hi,Y(p)+E(p))}
 let pad=Math.max(mag ? .18 : .1,(hi-lo)*.1);lo-=pad;hi+=pad;
 let X=t=>90+790*(t-x0)/(x1-x0),yy=v=>23+310*(mag?(v-lo)/(hi-lo):(hi-v)/(hi-lo));
 const line=(x1,y1,x2,y2,stroke='#dbe3e8')=>el('line',{x1,y1,x2,y2,stroke,'stroke-width':1.3});
 const label=(x,y,str,anchor='middle')=>el('text',{x,y,'text-anchor':anchor,fill:'#3e5667','font-size':15},str);
 for(let i=0;i<6;i++){let v=lo+(hi-lo)*i/5,t=x0+(x1-x0)*i/5;line(84,yy(v),890,yy(v));label(76,yy(v)+5,fmt(v,mag?2:1),'end');label(X(t),360,fmt(t,n?1:0))}
 label(492,391,'MJD (UTC)');label(17,175,mag?'AB magnitude':'Flux (µJy)').setAttribute('transform','rotate(-90 17 175)');
 if(!mag&&lo<0&&hi>0)line(84,yy(0),890,yy(0),'#8a97a3');
 for(let p of [...a].sort((a,b)=>(a[4]!=null)-(b[4]!=null))){
 let x=X(p[0]),y=yy(Y(p)),fill=colors[p[2]]||'#455667',islim=mag&&p[4]==null;
 if(!islim)line(x,yy(Y(p)-E(p)),x,yy(Y(p)+E(p)),fill);
 let dot=islim?el('path',{d:'M'+(x-4)+' '+(y-3)+'h8l-4 7z',fill:'white',stroke:fill,opacity:.62}):p[1]==='ATLAS'?el('rect',{x:x-4,y:y-4,width:8,height:8,fill}):p[1]==='LSST'?el('path',{d:'M'+x+' '+(y-5)+'l5 5 -5 5 -5 -5z',fill}):el('circle',{cx:x,cy:y,r:4,fill});
 let info=p[1]+' '+p[2]+'  /  '+p[7]+'  /  MJD '+fmt(p[0],5)+'  /  '+new Date((p[0]-40587)*86400000).toISOString().slice(0,16).replace('T',' ')+' UTC  /  '+(islim?'> ':'')+fmt(Y(p),3)+(islim?'':' ± '+fmt(E(p),3))+(mag?' mag':' µJy');
 dot.onmouseenter=()=>{$('hover').textContent=info};dot.onclick=dot.onmouseenter;
 }
}
choose(key)
</script></html>'''


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    src=ap.add_mutually_exclusive_group(required=True)
    src.add_argument('folder',nargs='?',type=Path)
    src.add_argument('--fetch',metavar='UTAH_TIMESTAMP')
    ap.add_argument('--no-open',action='store_true')
    args=ap.parse_args()
    if args.fetch:
        if not re.fullmatch(STAMP,args.fetch): ap.error('Invalid timestamp')
        dest=Path.home()/'Downloads'/('TDE_review_'+args.fetch)
        dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():
            print('Downloading saved test photometry. Use your Utah login and Duo.',flush=True)
            fetch(args.fetch,dest)
            path=dest/'light_curves.html'
        else:
            path=review(dest,args.fetch)
    else:
        path=review(args.folder.expanduser())
    print(path)
    if not args.no_open: webbrowser.open(path.resolve().as_uri())
