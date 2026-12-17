"""Actual local exports exercising shot-bound handoff routing, synthetic controls only."""
import hashlib
import json
import os
import subprocess
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from creator_studio.engine import render, validate
from creator_studio.hybrid_footage import choose_footage
from creator_studio.web_handoff import shot_key, load_handoff
from creator_studio.commons_reference import ReferenceDiscovery
from test_mixed_studio import source_clip, tone, TOPICS
from test_spatial_environments import frame

class PixelFixtureVerifier:
    """Deterministic test double; checks pixels, NOT a semantic model."""
    def __init__(self, allowed):
        self.allowed = allowed
        self.calls = 0

    def score(self, image, query):
        self.calls += 1
        # Distinguish the bright fixture subject from its textured background.
        bright = sum(1 for r,g,b in image.convert("RGB").getdata() if r>200 and g>150 and b>90)
        return .7 if query in self.allowed and bright>300 else .05


def make_handoff(root, topic, narration, idx):
    source, _ = source_clip(root, topic, idx)
    clip=root/"approved.mp4"
    subprocess.run(["ffmpeg","-v","error","-y","-i",str(source),"-vf",
        "scale=540:960,setpts=1.4*PTS,fps=30","-c:v","libx264","-threads","2",str(clip)],check=True)
    item={"status":"operator_reviewed","source":f"https://www.pexels.com/video/test-fixture-{idx+100}/",
          "license":"Pexels License","license_url":"https://www.pexels.com/license/",
          "acquisition":"official_download","restrictions_cleared":True,"creator":"Synthetic test fixture",
          "shot_key":shot_key(topic,narration),"sha256":hashlib.sha256(clip.read_bytes()).hexdigest(),
          "file":clip.name,"title":topic}
    manifest=root/"handoff.json"
    manifest.write_text(json.dumps({"version":1,"items":[item]}))
    return manifest,item


class HybridFootageTests(unittest.TestCase):
    def test_contract(self):
        scene={"narration":"A subject moves.","query":"battery","explainer":{"intent":"cause_effect","subject":"battery","target":"bulb"},"footage_alternative":True}
        spec={"title":"Test","scenes":[scene],"stock":True}
        self.assertTrue(validate(spec)["scenes"][0]["footage_alternative"])
        for change in ({"footage_alternative":False},{"query":""},{"explainer":None},{"studio_alternative":True}):
            with self.assertRaises(ValueError):
                validate({**spec,"scenes":[{**scene,**change}]})
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"CREATOR_CLOUD":"0","CREATOR_COMPACT":"0","CREATOR_HYBRID_EXPLAINER":"1"}):
            for invalid in ({**spec,"stock":False},{**spec,"scenes":[scene]*3}):
                with self.assertRaises(ValueError):
                    render(invalid,Path(tmp)/"blocked",360)

    def test_actual_export_and_rejections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for idx,(topic,subject,target) in enumerate(TOPICS):
                with self.subTest(topic=topic):
                    media=root/f"media-{idx}";media.mkdir()
                    narration=f"The subject is {topic}."
                    manifest,item=make_handoff(media,topic,narration,idx)
                    scene={"heading":topic,"narration":narration,"query":topic,
                           "explainer":{"intent":"cause_effect","subject":subject,"target":target}}
                    before={"title":topic,"stock":True,"scenes":[scene]}
                    after={**before,"scenes":[{**scene,"footage_alternative":True}]}
                    verifier=PixelFixtureVerifier({topic,narration})
                    env={"CREATOR_CLOUD":"0","CREATOR_COMPACT":"0","CREATOR_HYBRID_EXPLAINER":"1",
                         "CREATOR_SEMANTIC_MODEL":"fixture","CREATOR_WEB_HANDOFF":str(manifest),
                         "CREATOR_LOCAL_MUSIC":"","CREATOR_STUDIO_MEDIA":"","CREATOR_COMMONS_REFERENCES":"0",
                         "CREATOR_COMMONS_VERIFIED_SEARCH":"0","CREATOR_CONTINUOUS_ORIGINAL_MOTION":"0"}
                    with patch.dict(os.environ,env),patch("creator_studio.engine.SemanticVerifier",return_value=verifier),patch("creator_studio.engine.speak",tone),patch("creator_studio.engine.search_stock",side_effect=AssertionError("Network prohibited")):
                        a=render(before,root/f"before-{idx}",360)
                        b=render(after,root/f"after-{idx}",360)
                        with patch("creator_studio.engine.SemanticVerifier",return_value=PixelFixtureVerifier(set())):
                            failed=render(after,root/f"fallback-{idx}",360)
                    old=a["visual_sources"][0];new=b["visual_sources"][0]
                    print(topic,"baseline",a["frame_motion_review"]["shots"][0]["candidate_seconds"],
                          "after",b["frame_motion_review"]["shots"][0]["candidate_seconds"],
                          new.get("footage_alternative_decision"),flush=True)
                    self.assertEqual(old["kind"],"original_animated_explainer")
                    self.assertEqual(failed["visual_sources"][0]["kind"],old["kind"])
                    self.assertEqual(failed["credits"],a["credits"])
                    baseline_frame=frame(root/f"before-{idx}"/"final.mp4",2.0)
                    fallback_frame=frame(root/f"fallback-{idx}"/"final.mp4",2.0)
                    self.assertEqual(ImageChops.difference(baseline_frame,fallback_frame).getbbox(),None)
                    selected_frame=frame(root/f"after-{idx}"/"final.mp4",2.0)
                    delta=sum(ImageStat.Stat(ImageChops.difference(baseline_frame,selected_frame)).mean)/3
                    self.assertGreater(delta,15)
                    print(topic,"actual exported RGB MAD",round(delta,2),flush=True)
                    self.assertEqual(new["kind"],"stock_footage")
                    self.assertEqual(new["asset_sha256"],item["sha256"])
                    self.assertTrue(new["semantic_evidence"]["accepted"])
                    self.assertTrue(new["footage_alternative_decision"]["attempts"][0]["segments"][0]["captioned_semantic_evidence"]["accepted"])
                    self.assertEqual(verifier.calls,12)
                    self.assertAlmostEqual(a["duration"],b["duration"],delta=.05)
                    self.assertEqual(a["caption_measured_scenes"],b["caption_measured_scenes"])
                    self.assertEqual(b["credits"][0]["source"],item["source"])
                    self.assertFalse(b["hybrid_review"]["semantic_verified"])
                    self.assertFalse(b["frame_motion_review"]["purposeful_motion_verified"])
                    for label in ("before","after","fallback"):
                        subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(root/f"{label}-{idx}"/"final.mp4"),"-f","null","-"],check=True,timeout=30)
                    # Reference-only entries must be freshly resolved through the
                    # official provider; exercise its real checksum check on bytes.
                    original=media/"approved.mp4"
                    reference="https://commons.wikimedia.org/wiki/File:Fixture_"+str(idx)+".webm"
                    resolved={"provider":"commons","kind":"video","source":reference,
                              "url":"https://upload.wikimedia.org/wikipedia/commons/test",
                              "license":"CC-BY-3.0","license_url":"https://creativecommons.org/licenses/by/3.0/",
                              "photographer":"Synthetic fixture","title":topic,"acquisition":"commons_exact_reference",
                              "rights_review":"provider_metadata","provider_sha1":hashlib.sha1(original.read_bytes()).hexdigest(),
                              "asset_bytes":original.stat().st_size}
                    ref_entry={"status":"reference_only","shot_key":shot_key(topic,narration),"source":reference}
                    ref_output=root/f"reference-{idx}.mp4"
                    def fake_download(url,target,**kwargs):
                        shutil.copyfile(original,target)
                    def resolve_and_choose(match):
                        with patch("creator_studio.commons_reference.resolve",return_value=match.copy()),patch("creator_studio.commons_reference.commons.download",side_effect=fake_download):
                            return choose_footage([],scene,verifier,set(),root/f"before-{idx}"/"explainer-01.mp4",
                                                  ref_output,4.5,(360,640),reference_discovery=ReferenceDiscovery([ref_entry]))
                    match,_,audit=resolve_and_choose(resolved)
                    self.assertEqual(audit["chosen"],"footage")
                    self.assertEqual(match["asset_sha256"],item["sha256"])
                    ref_output.unlink()
                    match,_,audit=resolve_and_choose({**resolved,"provider_sha1":"0"*40})
                    self.assertIsNone(match)
                    self.assertEqual(audit["attempts"][0]["stage"],"integrity")
                    self.assertFalse(ref_output.exists())
                    # Reject wrong binding, missing verifier, used source, wrong pixel semantics, tampering.
                    entries=load_handoff(manifest)
                    fallback=root/f"before-{idx}"/"explainer-01.mp4"
                    out=root/f"reject-{idx}.mp4"
                    def reject(entries, scene, verifier, used, stage=None):
                        m,_,audit=choose_footage(entries,scene,verifier,used,fallback,out,4.5,(360,640))
                        self.assertIsNone(m);self.assertFalse(out.exists())
                        self.assertEqual(audit["chosen"],"explainer")
                        if stage:self.assertEqual(audit["attempts"][0]["stage"],stage)
                    reject(entries,{**scene,"narration":"Unrelated topic"},verifier,set())
                    reject(entries,scene,None,set())
                    reject(entries,scene,verifier,{item["source"]})
                    reject(entries,scene,PixelFixtureVerifier(set()),set(),"semantics")
                    # Freeze actual video while preserving matching metadata/digest.
                    frozen=media/"frozen.mp4"
                    subprocess.run(["ffmpeg","-v","error","-y","-i",str(media/"approved.mp4"),
                        "-frames:v","1",str(media/"still.png")],check=True)
                    subprocess.run(["ffmpeg","-v","error","-y","-loop","1","-i",str(media/"still.png"),
                        "-t","5","-r","30","-c:v","libx264","-threads","2",str(frozen)],check=True)
                    manifest.write_text(json.dumps({"version":1,"items":[{**item,"file":frozen.name,
                        "sha256":hashlib.sha256(frozen.read_bytes()).hexdigest()}]}))
                    reject(load_handoff(manifest),scene,verifier,set(),"motion")
                    with (media/"approved.mp4").open("ab") as f:f.write(b"changed")
                    reject(entries,scene,verifier,set(),"integrity")
                    manifest.write_text(json.dumps({"version":1,"items":[{**item,"status":"reference_only"}]}))
                    self.assertEqual(load_handoff(manifest),[])
