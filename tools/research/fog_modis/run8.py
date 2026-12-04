import sys,os,datetime as dt; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from score3 import *
from ev import era5
from barra import daily
NAMES=['cromwell','alexandra','queenstown','lauder','wanaka']
data={n:build(n) for n in NAMES}
def fogmask(D,F,b7):
    wt=(F[:,0]>0.72)&(F[:,1]<0.1); wa=(F[:,2]>0.72)&(F[:,3]<0.1)
    water=np.nanmax(np.c_[F[:,4],F[:,6]],1)>b7
    c=np.where(wt&wa,2,np.where(wt|wa,1,0))
    fog=(c==2)&water
    idx={d:i for i,d in enumerate(D)}; f2=fog.copy()
    for i,d in enumerate(D):
        if c[i]>=1 and not fog[i]:
            a=idx.get(d-dt.timedelta(1)); b=idx.get(d+dt.timedelta(1))
            if a is not None and b is not None and fog[a] and fog[b]: f2[i]=True
    return f2
def base(n,kind,D,X):
    if kind=='sat': return X
    if kind=='era5':
        try: e=era5(*ST[n][1:])
        except FileNotFoundError: return None
        return np.array([e.get(d,np.nan) for d in D])
    b=daily(n); return np.array([b.get(d,np.nan) for d in D])
if __name__=='__main__':
  for b7 in (0.0,0.45,0.55):
    for kind in ('era5','barra'):
        row=[]
        for n in NAMES:
            D,S,X,F,H,s=data[n]; B=base(n,kind,D,X)
            if B is None: row.append(f'{n[:5]} —'); continue
            ok=~np.isnan(B); Dk=[d for d,o in zip(D,ok) if o]
            fog=fogmask(Dk,F[ok],b7); kt=B[ok]/H[ok]; P=np.where(fog,np.minimum(kt,0.25),kt)*H[ok]
            thr=0.2*np.mean(list(s.values())); st=runs(s,Dk,thr); b0=runs(dict(zip(Dk,B[ok])),Dk,thr); pr=runs(dict(zip(Dk,P)),Dk,thr)
            row.append(f'{n[:5]} {b0[0]:.0f}/{b0[1]}→{pr[0]:.0f}/{pr[1]} stn {st[0]:.0f}/{st[1]}')
        print(f'water>{b7} {kind:5s}',' | '.join(row))
