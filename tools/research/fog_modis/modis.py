import os, sys, urllib.request, datetime as dt, io
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *
W='https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS={L}&CRS=EPSG:4326&BBOX={b}&WIDTH=48&HEIGHT=48&FORMAT=image/png&TIME={d}'
SATS={'T':'MODIS_Terra_CorrectedReflectance_TrueColor','A':'MODIS_Aqua_CorrectedReflectance_TrueColor'}
def fetch(name,lat,lon,d,s):
    f=f'modis/{name}/{d}_{s}.png'
    if os.path.exists(f): return
    b=f'{lat-0.05},{lon-0.07},{lat+0.05},{lon+0.07}'
    for t in range(3):
        try: open(f,'wb').write(urllib.request.urlopen(W.format(L=SATS[s],b=b,d=d),timeout=60).read()); return
        except Exception as e: err=e
    print('fail',f,err,flush=True)
def days(y0=2016,y1=2025,months=(5,6,7)):
    d=dt.date(y0,1,1)
    while d.year<=y1:
        if d.month in months: yield d
        d+=dt.timedelta(1)
def white(name,d,s):
    f=f'modis/{name}/{d}_{s}.png'
    if not os.path.exists(f): return None
    a=np.asarray(Image.open(f).convert('RGB')).astype(float)
    if a.mean()<1: return None  # no data (swath gap)
    br=a.mean(2); sat=a.max(2)-a.min(2)
    return float(((br>170)&(sat<40)).mean())  # bright, grey-white pixels
if __name__=='__main__':
    names=sys.argv[1:] or ['cromwell','queenstown','alexandra']
    for n in names: os.makedirs(f'modis/{n}',exist_ok=True)
    jobs=[(n,ST[n][1],ST[n][2],d.isoformat(),s) for n in names for d in days() for s in 'TA']
    with ThreadPoolExecutor(12) as ex: list(ex.map(lambda j: fetch(*j), jobs))
    print('done',flush=True)
