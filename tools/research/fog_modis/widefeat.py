import os, sys, numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
def load(n,d,s):
    try: a=np.asarray(Image.open(f'wide/{n}/{d}_{s}.png').convert('RGB')).astype(float)/255
    except Exception: return None
    if a.mean()<0.01: return None
    return a
def pass_feats(a, dem, site_elev):
    br=a.mean(2); grey=a.max(2)-a.min(2)
    m=uniform_filter(br,5); sd=np.sqrt(np.maximum(uniform_filter(br**2,5)-m**2,0))
    cloud=(br>0.72)&(grey<0.1)&(sd<0.05)          # smooth grey-white: cloud or fog top
    c=slice(77,83)
    site_white=float(((br[c,c]>0.72)&(grey[c,c]<0.1)).mean())
    hi=dem>site_elev+500; lo=np.abs(dem-site_elev)<150
    return site_white, float(cloud[hi].mean()) if hi.any() else np.nan, float(cloud[lo].mean())
def day_feats(n,d,dem):
    se=dem[78:82,78:82].mean(); out=[]
    for s in 'TA':
        a=load(n,d,s); out+= list(pass_feats(a,dem,se)) if a is not None else [np.nan]*3
    return out   # T: site, hi-cloud, lo-cloud; A: same
