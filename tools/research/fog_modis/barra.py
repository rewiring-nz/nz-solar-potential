import os, sys, urllib.request, datetime as dt, csv, io
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *
BASE='https://thredds.nci.org.au/thredds/ncss/grid/ob53/output/reanalysis/AUS-11/BOM/ERA5/historical/hres/BARRA-R2/v1/1hr/{v}/latest/{v}_AUS-11_ERA5_historical_hres_BOM_BARRA-R2_v1_1hr_{ym}-{ym}.nc'
def months(a=(2015,6),b=(2025,11)):
    y,m=a
    while (y,m)<=b:
        yield f'{y}{m:02d}'; m+=1
        if m>12: y,m=y+1,1
def fetch(name,lat,lon,ym,v='rsds'):
    os.makedirs(f'barra/{name}',exist_ok=True); f=f'barra/{name}/{v}_{ym}.csv'
    if os.path.exists(f) and os.path.getsize(f)>1000: return
    u=BASE.format(v=v,ym=ym)+f'?var={v}&latitude={lat}&longitude={lon}&temporal=all&accept=csv'
    for t in range(4):
        try: open(f,'w').write(urllib.request.urlopen(u,timeout=180).read().decode()); return
        except Exception as e: err=e
    print('fail',name,ym,err,flush=True)
def daily(name,v='rsds'):
    out=defaultdict(float); n=defaultdict(int)
    import glob
    for f in glob.glob(f'barra/{name}/{v}_*.csv'):
        for r in csv.reader(open(f)):
            if r[0]=='time': continue
            t=dt.datetime.fromisoformat(r[0].replace('Z',''))+dt.timedelta(hours=12)
            # hourly mean over the hour ending at t (CMIP convention: time stamp mid-hour); treat as that hour
            out[t.date()]+=float(r[-1])*0.0036; n[t.date()]+=1
    return {k:v for k,v in out.items() if n[k]>=22}
if __name__=='__main__':
    jobs=[(n,ST[n][1],ST[n][2],ym) for n in ST for ym in months()]
    with ThreadPoolExecutor(8) as ex: list(ex.map(lambda j: fetch(*j), jobs))
    print('done',flush=True)
