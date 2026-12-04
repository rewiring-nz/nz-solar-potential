import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import *; from modis import days; from station_h0 import h0
from widefeat import day_feats
import numpy as np
for n in ['cromwell','queenstown','alexandra','lauder','wanaka']:
    s=station(n); dem=np.load(f'dem_{n}.npy'); lat=ST[n][1]
    D=[d for d in days() if d in s]
    F=np.array([day_feats(n,d.isoformat(),dem) for d in D]); np.save(f'wf_{n}.npy',F)
    S=np.array([s[d] for d in D]); thr=0.2*np.mean(list(s.values()))
    site=(F[:,0]>0.7)&(F[:,3]>0.7); hi=np.nanmean(F[:,[1,4]],1)
    print(n, 'site white both passes:',site.sum())
    for lab,m in [('hills clear (hi-cloud<0.3)',site&(hi<0.3)),('hills half',site&(hi>=0.3)&(hi<0.7)),('hills cloud (>=0.7)',site&(hi>=0.7))]:
        if m.sum(): print(f'   {lab:28s} n={m.sum():4d} dark {100*np.mean(S[m]<thr):3.0f}%  median MJ {np.median(S[m]):.1f}')
