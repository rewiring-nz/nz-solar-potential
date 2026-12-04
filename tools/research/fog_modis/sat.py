import json, urllib.request, datetime as dt, os, sys
sys.path.insert(0,os.path.dirname(__file__))
from ev import *
def sat(name, lat, lon, start='2015-07-01', end='2025-11-30'):
    f=f'sat_{name}.json'
    if not os.path.exists(f):
        u=(f'https://satellite-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}'
           f'&start_date={start}&end_date={end}&hourly=shortwave_radiation&timezone=Pacific%2FAuckland')
        open(f,'w').write(urllib.request.urlopen(u,timeout=300).read().decode())
    d=json.load(open(f)); h=d['hourly']; out=defaultdict(float); n=defaultdict(int)
    for t,v in zip(h['time'],h['shortwave_radiation']):
        if v is None: continue
        day=dt.date.fromisoformat(t[:10]); out[day]+=v*0.0036; n[day]+=1
    return {k:v for k,v in out.items() if n[k]>=22}, d.get('latitude'), d.get('longitude')
if __name__=='__main__':
    for n in ['cromwell','queenstown','alexandra','lauder','wanaka']:
        s=station(n); x,la,lo=sat(n,*ST[n][1:])
        print(n,(la,lo),'first',min(x),'| station',metrics(restrict(s,x)),'sat',metrics(restrict(x,s)),compare(s,x),'winter',compare(s,x,(5,6,7)))
