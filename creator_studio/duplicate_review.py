"""Independent near-repeat candidates from sampled exported pixels, not asset IDs.

The center band excludes captions and excludes scene boundaries. This is a
conservative grayscale composition proxy, not semantic/identity certification.
"""
from itertools import combinations, permutations
from PIL import ImageChops, ImageFilter, ImageStat

SAMPLE_COUNT = 3
MAX_SHOTS = 30
MAX_MAD = 4.0
MAX_CHANGED = .08


def fingerprints(frames):
    """Choose distinct temporal samples; low-information frames are unknown."""
    if len(frames) < 4:
        return []
    chosen = [frames[round((len(frames)-1)*p)] for p in (.2,.5,.8)]
    result=[]
    for frame in chosen:
        body=frame.crop((14,26,82,70)).filter(ImageFilter.GaussianBlur(.7))
        # Flat/near-blank content is not evidence of a repeat.
        edges=body.filter(ImageFilter.FIND_EDGES).crop((1,1,body.width-1,body.height-1))
        hist=edges.histogram()
        if ImageStat.Stat(body).stddev[0]>=10 and sum(hist[18:])/sum(hist)>=.025:
            result.append(body)
    return result


def _compare(a,b):
    diff=ImageChops.difference(a,b)
    mad=ImageStat.Stat(diff).mean[0]
    hist=diff.histogram()
    changed=sum(hist[18:])/sum(hist)
    return mad<=MAX_MAD and changed<=MAX_CHANGED,round(mad,3),round(changed,4)


def assess_duplicates(samples, total_shots):
    """Require two distinct matching sample pairs; report unknown coverage."""
    if not 1<=total_shots<=MAX_SHOTS:
        return {"status":"insufficient_evidence","repeat_candidate_count":None,"requires_human_review":True}
    usable={i:frames for i,frames in samples.items() if len(frames)>=2}
    pairs=[]
    indices=sorted(usable)
    for pos,i in enumerate(indices):
        a=usable[i]
        for j in indices[pos+1:]:
            b=usable[j]
            matrix=[[_compare(x,y) for y in b] for x in a]
            # One sample cannot satisfy multiple matches. At most six
            # permutations for the bounded three samples.
            best=[]
            width=min(len(a),len(b))
            for left in combinations(range(len(a)),width):
                for order in permutations(range(len(b)),width):
                    matches=[(k,l,matrix[k][l]) for k,l in zip(left,order) if matrix[k][l][0]]
                    if len(matches)>len(best):
                        best=matches
            if len(best)>=2:
                pairs.append({"scene_indices":[i,j],"matching_sample_pairs":len(best),
                              "mean_mad":round(sum(m[2][1] for m in best)/len(best),3)})
    complete=len(usable)==total_shots
    return {"status":"sampled" if complete else "partial_evidence" if usable else "insufficient_evidence",
            "method":"decoded_center_band_three_sample_near_repeat_v1",
            "sampled_shots":len(usable),"total_shots":total_shots,
            "repeat_candidate_count":len(pairs) if len(usable)>=2 or (complete and total_shots==1) else None,
            "compared_pairs":len(indices)*(len(indices)-1)//2,
            "pairs":pairs,"requires_human_review":True,"identity_verified":False}

