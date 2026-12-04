import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *; from modis import days; from sat import sat; from score2 import runs
import numpy as np, datetime as dt
from PIL import Image
def feats(n,d):
    out=[]
    for k in ('T','A','T7','A7'):
        f=f'modis/{n}/{d}_{k}.png'
        try: a=np.asarray(Image.open(f).convert('RGB')).astype(float)
        except Exception: out+=[np.nan]*2; continue
        c=a[18:30,18:30].reshape(-1,3)
        if c.mean()<2: out+= [np.nan]*2; continue
        out+=[c.mean()/255, (c.max(1)-c.min(1)).mean()/255] if k in('T','A') else [c[:,0].mean()/255, c[:,2].mean()/255]
    return out
def build(n):
    s=station(n); x=sat(n,*ST[n][1:])[0]; lat=ST[n][1]
    from station_h0 import h0
    D=[d for d in days() if d in s and d in x]
    F=np.array([feats(n,d.isoformat()) for d in D]); H=np.array([h0(lat,d.timetuple().tm_yday) for d in D])
    S=np.array([s[d] for d in D]); X=np.array([x[d] for d in D])
    return D,S,X,F,H,s
