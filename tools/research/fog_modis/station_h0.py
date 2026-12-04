import math
def h0(lat, doy):
    phi=math.radians(lat); dec=math.radians(23.45)*math.sin(2*math.pi*(284+doy)/365)
    ws=math.acos(max(-1,min(1,-math.tan(phi)*math.tan(dec)))); e0=1+0.033*math.cos(2*math.pi*doy/365)
    return 24*3600/math.pi*1367e-6*e0*(math.cos(phi)*math.cos(dec)*math.sin(ws)+ws*math.sin(phi)*math.sin(dec))
