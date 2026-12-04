import sys,os,datetime as dt; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from run9 import *
def fog_rule(D,F,BT,mode,k_min=264,hi_max=0.5):
    site=(F[:,0]>0.7)&(F[:,3]>0.7); one=(F[:,0]>0.7)^(F[:,3]>0.7)
    hi=np.nanmean(F[:,[1,4]],1); warm=BT>=k_min
    fog={'hills':site&(hi<hi_max),'warm':site&warm,'either':site&((hi<hi_max)|warm),'both':site&(hi<hi_max)&warm}[mode]
    idx={d:i for i,d in enumerate(D)}; f2=fog.copy()
    for i,d in enumerate(D):
        if (site[i] or one[i]) and not fog[i]:
            a=idx.get(d-dt.timedelta(1)); b=idx.get(d+dt.timedelta(1))
            if a is not None and b is not None and fog[a] and fog[b]: f2[i]=True
    return f2
def ev(mode,cap,kind,k_min=264):
    row=[]
    for n in NAMES:
        s=station(n); lat=ST[n][1]; Dall=[d for d in days() if d in s]; F=np.load(f'wf_{n}.npy'); BT=np.load(f'bt_{n}.npy')
        if kind=='era5':
            try: e=era5(*ST[n][1:])
            except FileNotFoundError: row.append(f'{n[:5]} —'); continue
        else: e=daily(n)
        keep=[i for i,d in enumerate(Dall) if d in e]; D=[Dall[i] for i in keep]; F2=F[keep]; B2=BT[keep]
        H=np.array([h0(lat,d.timetuple().tm_yday) for d in D]); B=np.array([e[d] for d in D]); S=np.array([s[d] for d in D])
        fog=fog_rule(D,F2,B2,mode,k_min); kt=B/H; P=np.where(fog,np.minimum(kt,cap),kt)*H
        thr=0.2*np.mean(list(s.values())); st=runs(s,D,thr); pr=runs(dict(zip(D,P)),D,thr)
        row.append(f'{n[:5]} {pr[0]:.0f}/{pr[1]} ({st[0]:.0f}/{st[1]}) r{np.corrcoef(S,P)[0,1]:.2f}')
    return ' | '.join(row)
if __name__=='__main__':
    for kind in ('era5','barra'):
        for mode in ('hills','warm','either'):
            print(f'{kind:5s} {mode:6s}', ev(mode,0.2,kind))
