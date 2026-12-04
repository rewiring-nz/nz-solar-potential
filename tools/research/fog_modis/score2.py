import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *; from modis import white, days; from sat import sat
import numpy as np
def runs(series, D, thr):
    best=run=0; prev=None; low=0
    for d in D:
        l=series[d]<thr; low+=l
        run = run+1 if l and prev and (d-prev).days==1 and run>0 else (1 if l else 0)
        best=max(best,run); prev=d
    return round(100*low/len(D),1), best
if __name__=="__main__":
 for n in sys.argv[1:] or ['cromwell','queenstown','alexandra']:
     s=station(n); x=sat(n,*ST[n][1:])[0]
     thr=0.2*np.mean(list(s.values()))
     D=[d for d in days() if d in s and d in x]
     w=np.array([np.mean([v for v in (white(n,d.isoformat(),'T'),white(n,d.isoformat(),'A')) if v is not None] or [0]) for d in D])
     S=np.array([s[d] for d in D]); X=np.array([x[d] for d in D])
     # leave-one-year-out fit: S ~ X * (a + b*w)  (fog dims what the satellite calls sunlight)
     yrs=np.array([d.year for d in D]); P=np.zeros_like(S)
     for y in set(yrs):
         tr=yrs!=y; A=np.c_[X[tr], X[tr]*w[tr]]
         coef=np.linalg.lstsq(A,S[tr],rcond=None)[0]; P[~tr]=np.c_[X[~tr],X[~tr]*w[~tr]]@coef
     hyb=dict(zip(D,P))
     print(n, f'thr {thr:.2f} MJ | station', runs(s,D,thr), '| sat', runs(x,D,thr), f'r {np.corrcoef(S,X)[0,1]:.2f}', '| sat+MODIS', runs(hyb,D,thr), f'r {np.corrcoef(S,P)[0,1]:.2f}', 'coef', np.round(coef,2))
     if n=='cromwell':
         import datetime as dt
         print('   Jun 2023  stn/sat/hyb:', ' '.join(f'{d.day}:{s[d]:.1f}/{x[d]:.1f}/{hyb[d]:.1f}' for d in D if d.year==2023 and d.month==6 and 5<=d.day<=27))
