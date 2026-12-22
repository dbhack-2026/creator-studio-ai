"""Deterministic, bounded multi-actor translation tracks for trusted scene models."""
from bisect import bisect_right
from math import isfinite


def sample_track(keys, time):
    """Interpolate authored (time, xyz) knots; hold outside the track."""
    if not 2 <= len(keys) <= 8 or not isfinite(time):
        raise ValueError("Invalid choreography track")
    if (not all(isfinite(t) and len(pos)==3 and all(isfinite(v) and abs(v)<=8 for v in pos)
                for t,pos in keys)
            or not all(a[0]<b[0] for a,b in zip(keys,keys[1:]))):
        raise ValueError("Invalid choreography knots")
    times=[k[0] for k in keys]
    t=max(times[0],min(times[-1],time))
    i=min(len(keys)-2,bisect_right(times,t)-1)
    start,a=keys[i]
    end,b=keys[i+1]
    f=(t-start)/(end-start)
    f=f*f*(3-2*f)
    return tuple(x+(y-x)*f for x,y in zip(a,b))


def assembly_poses(starts, duration, time):
    """Two separate modules align before the open cover descends.

    Scene geometry is illustrative, with normalized coordinates rather
    than engineering tolerances or a collision/physics simulation.
    """
    if (len(starts)!=3 or starts[0]!=0 or not all(isfinite(t) for t in (*starts,duration))
            or not 0<starts[1]<starts[2]<duration):
        raise ValueError("Assembly requires three ordered beats")
    _,align,close=starts
    dock=align+(close-align)*.78
    finish=close+(duration-close)*.82
    poses={}
    for name,sign in (("left",-1),("right",1)):
        poses[name]=sample_track([
            (0.,(sign*1.67,0.,.40)),
            (align,(sign*1.67,0.,.40)),
            (dock,(sign*.66,0.,.40)),
            (close,(sign*.66,0.,.125)),
        ],time)
    poses["cover"]=sample_track([(0.,(0.,0.,1.22)),(close,(0.,0.,1.22)),
                                (finish,(0.,0.,.47))],time)
    return poses
