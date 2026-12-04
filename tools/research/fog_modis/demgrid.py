import glob, numpy as np, rasterio, os, sys
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from ev import ST
from wide import bbox
from rasterio.merge import merge
def grid(lat,lon,n=160):
    tiles=[rasterio.open(f) for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)),'dem','*.tif'))]
    s,w,nn,e=bbox(lat,lon)
    arr,tr=merge(tiles,bounds=(w,s,e,nn))
    a=arr[0]; inv=~tr
    lats=nn-(np.arange(n)+0.5)*(nn-s)/n; lons=w+(np.arange(n)+0.5)*(e-w)/n
    out=np.zeros((n,n))
    for i,la in enumerate(lats):
        cols,rows=inv*(lons,np.full(n,la))
        out[i]=a[np.clip(np.array(rows).astype(int),0,a.shape[0]-1),np.clip(np.array(cols).astype(int),0,a.shape[1]-1)]
    return out
if __name__=='__main__':
    for n,(ag,la,lo) in ST.items():
        g=grid(la,lo); np.save(f'dem_{n}.npy',g); print(n,'site',round(g[78:82,78:82].mean()),'min',round(g.min()),'max',round(g.max()))
