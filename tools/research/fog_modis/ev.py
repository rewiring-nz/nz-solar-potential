"""Shared evaluation: a station's daily sunlight against a candidate daily series.

metrics(): share of May-July days under a fifth of the series' yearly mean, and the
longest run of them (the measure in BACKLOG.md, Low-solar runs).
"""
import csv, json, base64, datetime as dt, math
from collections import defaultdict
import numpy as np
from pathlib import Path
ROOT=str(Path(__file__).resolve().parents[3])  # repo root: data/stations and climate/era5
ST={'cromwell':(26381,-45.05,169.2),'alexandra':(43904,-45.25,169.4),'wanaka':(41237,-44.7,169.15),
    'lauder':(5535,-45.04,169.68),'queenstown':(5451,-45.02,168.74)}
def station(name):
    ag=ST[name][0]
    import glob
    f=glob.glob(f'{ROOT}/data/stations/{ag}__*')[0]
    hourly='hourly' in f
    sums=defaultdict(float); n=defaultdict(int)
    with open(f,encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh):
            try: v=float(r['Radiation [MJ/m2]'])
            except: continue
            t=dt.datetime.fromisoformat(r['Observation time UTC'].replace('Z',''))
            if hourly:
                d=(t+dt.timedelta(hours=12)).date()  # NZST
                sums[d]+=v; n[d]+=1
            else:
                d=(t+dt.timedelta(hours=12)).date() if t.hour>12 else t.date()
                sums[d]=v; n[d]=24
    return {d:s for d,s in sums.items() if n[d]>=22 or not hourly}
def era5(lat,lon):
    c=f'{round(lat*4)/4:.2f}_{round(lon*4)/4:.2f}'
    d=json.load(open(f'{ROOT}/climate/era5/{c}.json'))
    raw=base64.b64decode(d['v']); s=dt.date.fromisoformat(d['start'])
    return {s+dt.timedelta(i):raw[i]/d['q'] for i in range(len(raw))}
def metrics(series, years=(2016,2025), months=(5,6,7)):
    vals=list(series.values()); thr=0.2*np.mean(vals)
    days=sorted(d for d in series if years[0]<=d.year<=years[1] and d.month in months)
    low=[series[d]<thr for d in days]
    run=best=0; prev=None
    for d,l in zip(days,low):
        run = run+1 if l and prev and (d-prev).days==1 and run>0 else (1 if l else 0)
        best=max(best,run); prev=d
    return dict(n=len(days), low_pct=round(100*np.mean(low),1), longest=best)
def compare(a,b,months=None):
    k=sorted(set(a)&set(b)); 
    if months: k=[d for d in k if d.month in months]
    x=np.array([a[d] for d in k]); y=np.array([b[d] for d in k])
    return dict(n=len(k), r=round(float(np.corrcoef(x,y)[0,1]),3), ratio=round(float(y.mean()/x.mean()),3))
def restrict(s, ref): return {d:v for d,v in s.items() if d in ref}
