import sys,os,datetime as dt; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *; from modis import days; from station_h0 import h0; from score2 import runs
from barra import daily
import numpy as np
NAMES=['cromwell','alexandra','lauder','wanaka','queenstown']
def fogmask(D,F,hi_max,persist=True):
    site=(F[:,0]>0.7)&(F[:,3]>0.7); one=(F[:,0]>0.7)^(F[:,3]>0.7)
    hi=np.nanmean(F[:,[1,4]],1); fog=site&(hi<hi_max)
    if persist:
        idx={d:i for i,d in enumerate(D)}; f2=fog.copy()
        for i,d in enumerate(D):
            if (site[i] or one[i]) and not fog[i]:
                a=idx.get(d-dt.timedelta(1)); b=idx.get(d+dt.timedelta(1))
                if a is not None and b is not None and fog[a] and fog[b]: f2[i]=True
        fog=f2
    return fog
def evaluate(hi_max,cap,persist,kind):
    row=[]
    for n in NAMES:
        s=station(n); lat=ST[n][1]; Dall=[d for d in days() if d in s]; F=np.load(f'wf_{n}.npy')
        if kind=='era5':
            try: e=era5(*ST[n][1:])
            except FileNotFoundError: row.append(f'{n[:5]} —'); continue
        else: e=daily(n)
        keep=[i for i,d in enumerate(Dall) if d in e]; D=[Dall[i] for i in keep]; F=F[keep]
        H=np.array([h0(lat,d.timetuple().tm_yday) for d in D]); B=np.array([e[d] for d in D]); S=np.array([s[d] for d in D])
        fog=fogmask(D,F,hi_max,persist); kt=B/H; P=np.where(fog,np.minimum(kt,cap),kt)*H
        thr=0.2*np.mean(list(s.values())); st=runs(s,D,thr); pr=runs(dict(zip(D,P)),D,thr)
        row.append(f'{n[:5]} {pr[0]:.0f}/{pr[1]} (stn {st[0]:.0f}/{st[1]}) r{np.corrcoef(S,P)[0,1]:.2f}')
    return ' | '.join(row)
if __name__=='__main__':
    for kind in ('barra','era5'):
        for hi_max in (0.3,0.5,0.7,1.01):
            print(f'{kind:5s} hills<{hi_max} cap .25 :', evaluate(hi_max,0.25,True,kind))
