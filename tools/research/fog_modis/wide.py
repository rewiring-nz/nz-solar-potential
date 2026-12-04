import os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import ST
from modis import days, SATS
W='https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap&VERSION=1.3.0&LAYERS={L}&CRS=EPSG:4326&BBOX={b}&WIDTH=160&HEIGHT=160&FORMAT=image/png&TIME={d}'
DLAT,DLON=0.2,0.28
def bbox(lat,lon): return (lat-DLAT,lon-DLON,lat+DLAT,lon+DLON)
def fetch(n,d,s):
    f=f'wide/{n}/{d}_{s}.png'
    if os.path.exists(f): return
    lat,lon=ST[n][1:]; b=','.join(f'{v:.4f}' for v in bbox(lat,lon))
    for t in range(3):
        try: open(f,'wb').write(urllib.request.urlopen(W.format(L=SATS[s],b=b,d=d),timeout=60).read()); return
        except Exception as e: err=e
    print('fail',f,err,flush=True)
if __name__=='__main__':
    for n in ST: os.makedirs(f'wide/{n}',exist_ok=True)
    jobs=[(n,d.isoformat(),s) for n in ST for d in days() for s in 'TA']
    with ThreadPoolExecutor(12) as ex: list(ex.map(lambda j: fetch(*j), jobs))
    print('done',flush=True)
