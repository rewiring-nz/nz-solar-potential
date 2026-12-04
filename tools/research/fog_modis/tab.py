import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from score3 import *
for n in ['cromwell','alexandra','queenstown']:
    D,S,X,F,H,s=build(n)
    wt=(F[:,0]>0.72)&(F[:,1]<0.1); wa=(F[:,2]>0.72)&(F[:,3]<0.1)
    snowT=F[:,4]<0.45  # band7 low in 721 red channel = snow/ice
    kx=X/H; ks=S/H
    print(n)
    for lab,m in [('both white',wt&wa),('one white',wt^wa),('neither',~wt&~wa)]:
        for clab,c in [('sat says sunny (kt>0.45)',kx>0.45),('sat says cloudy',kx<=0.45)]:
            mm=m&c
            if mm.sum()<5: continue
            print(f'   {lab:10s} {clab:26s} n={mm.sum():4d}  station kt median {np.median(ks[mm]):.2f}  dark {100*np.mean(S[mm]<0.2*np.mean(list(s.values()))):.0f}%  sat kt {np.median(kx[mm]):.2f}  snow-flag {100*np.mean(snowT[mm]):.0f}%')
