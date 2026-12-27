"""Conservative, native-pixel periodic grid diagnostic for generated video.

The signal is deliberately not a general aesthetic classifier: repeated,
high-frequency patterns across unrelated image regions, even with varying phase, are a
candidate for decoder corruption. Genuine repetitive imagery can also flag.
"""
import math
import subprocess

from PIL import Image, ImageFilter, ImageChops

_PERIODS = (2, 3, 4, 6, 8, 12, 16)
_TILE = 48
METHOD = "native_tile_periodicity_proxy_v3"


def _rms(values):
    return math.sqrt(sum(v*v for v in values)/len(values))


def _sample_tiles(channel):
    # Align spatial samples to global phase for all periods. Native pixels
    # are required; resizing can eliminate the repeating decoder artifact.
    residual = ImageChops.subtract(channel, channel.filter(ImageFilter.BoxBlur(3)), offset=128)
    w, h = channel.size
    nx, ny = w//_TILE, h//_TILE
    if nx < 4 or ny < 3:
        return []
    xs = sorted({round(i*(nx-1)/4)*_TILE for i in range(5)})
    ys = sorted({round(i*(ny-1)/3)*_TILE for i in range(4)})
    return [[v-128 for v in residual.crop((x,y,x+_TILE,y+_TILE)).tobytes()]
            for y in ys for x in xs]


def _profile(tile, period):
    profile = [0.]*(period*period)
    for y in range(_TILE):
        row = (y % period)*period
        for x in range(_TILE):
            profile[row+x%period] += tile[y*_TILE+x]
    n = (_TILE//period)**2
    mean=sum(profile)/(period*period*n)
    return [v/n-mean for v in profile]


def inspect_frame(image):
    """Return a calibrated-for-fixtures corruption candidate, not approval."""
    best = None
    best_rank = None
    for name, channel in zip(("luma", "cb", "cr"), image.convert("YCbCr").split()):
        tiles = _sample_tiles(channel)
        if len(tiles) < 12:
            continue
        residual_rms = [_rms(t) for t in tiles]
        for period in _PERIODS:
            profiles = [_profile(t,period) for t in tiles]
            mean_profile = [sum(v)/len(profiles) for v in zip(*profiles)]
            amplitude = _rms(mean_profile)
            norm = math.sqrt(sum(v*v for v in mean_profile))
            strong = 0
            locally_strong = 0
            for profile, residual in zip(profiles,residual_rms):
                pnorm=math.sqrt(sum(v*v for v in profile))
                similarity=(sum(a*b for a,b in zip(profile,mean_profile))/(pnorm*norm)
                            if pnorm and norm else 0.)
                local_amplitude = _rms(profile)
                explained = local_amplitude/max(residual,1)
                if local_amplitude>=6 and explained>=.45:
                    locally_strong += 1
                    if similarity>=.8:
                        strong += 1
            support=strong/len(profiles)
            local_support = locally_strong/len(profiles)
            candidate = amplitude >= 7 and support >= .75
            # A decoder can produce the same tile period with different phases.
            # Widespread local periodicity is ambiguous, so hold for review
            # even when the global average cancels out.
            local_suspect = local_support >= .60
            suspect = (amplitude >= 6 and support >= .35) or local_suspect
            r={"channel":name,"period_px":period,"phase_amplitude_8bit":round(amplitude,3),
               "coherent_tile_fraction":round(support,3),
               "local_periodic_tile_fraction":round(local_support,3),
               "local_suspect":local_suspect,"tiles":len(tiles),
               "candidate":candidate,"suspect":suspect}
            # A weak but pervasive signal must not obscure a stronger candidate.
            rank = (candidate,suspect,max(support,local_support),amplitude*support)
            if best_rank is None or rank > best_rank:
                best_rank = rank
                best=r
    return best


def assess_video(path, start, seconds, source_dimensions):
    """Three bounded native RGB samples; no artifact uploads, no approval."""
    w,h=source_dimensions
    cw,ch=min(w,960)//2*2,min(h,720)//2*2
    reports=[]
    for fraction in (.15,.5,.85):
        cmd=["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
             "-f","mov","-threads","1","-ss",f"{start+seconds*fraction:.6f}","-i",str(path),
             "-map","0:v:0","-an","-sn","-dn","-filter_threads","1",
             "-vf",f"crop={cw}:{ch},format=rgb24","-frames:v","1","-c:v","rawvideo",
             "-threads","1","-f","rawvideo","pipe:1"]
        try:
            raw=subprocess.run(cmd,capture_output=True,check=True,timeout=15).stdout
        except (OSError,subprocess.SubprocessError):
            continue
        if len(raw)!=cw*ch*3:
            continue
        result=inspect_frame(Image.frombytes("RGB",(cw,ch),raw))
        if result is not None:
            reports.append(result)
    count=sum(r["candidate"] for r in reports)
    suspects=sum(r["suspect"] for r in reports)
    # A single flagged sample warrants review before the footage is staged;
    # do not silently ignore a potentially corrupt interval.
    status="grid_candidate" if count or suspects>=2 else "evidence_unavailable" if len(reports)!=3 else "review_uncertain" if suspects else "not_flagged"
    return {"method":METHOD,"status":status,"samples":reports,
            "flagged_samples":count,"suspect_samples":suspects,"requires_human_review":True,"quality_verified":False}

