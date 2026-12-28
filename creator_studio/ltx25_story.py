"""Private LTX-2.5 Kaggle shot bundles using the visually approved 49-frame profile.

No provider API, model download, GPU scheduling or publishing. A reviewed
continuation anchor preserves the exact last decoded frame, not identity proof.
"""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

from . import generative_shot as worker, video_asset, visual_asset
from .scene_direction import prepare

PROFILE = {
    "id": "ltx25-int8-kaggle-t4-v1",
    "model_revision": "69ecadd4932572caf956135d41cbcdbd697aa442",
    "comfy_revision": "3640a9fa3db75e9cfc47a5f6f80e20f0ed6008ed",
    "workflow_revision": "0b7d926a3ea5e40a26e930dae06813d79c572b45",
    "workflow_sha256": "5bff34b6edcf4173309425e4dd70ca1ddbb107298c922d143e0c9ae3459e371f",
    "width": 1280, "height": 768, "fps": 24, "frames": 49,
    "benchmark_seconds": 386.66,
    "benchmark_sha256": "9785f65ff4399207d9e239c1fbe602cfb5f82bcd7aa19806d26f678ca5ac9364",
    "hardware": "single Tesla T4 with host offload",
    "flags": ["--lowvram", "--fp16-unet", "--fp16-text-enc", "--fp32-vae",
              "--reserve-vram", "2", "--disable-all-custom-nodes", "--offline"],
}
WEIGHTS = {
    "transformer": "ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
    "text": "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "video_vae": "ltx-2.5-video-vae-conv-bf16.safetensors",
    "audio_vae": "ltx-2.5-audio-vae-bf16.safetensors",
    "upscale": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
}
SIZE = (1280, 768)
NEGATIVE = ("pc game, console game, video game, cartoon, childish, ugly, flickering, "
            "morphing face, unnatural limbs, jitter, blurry, grainy, text, watermark")


def graph(prompt, seed, image):
    """The successful 33-node API graph, with only prompt, seed and image changed."""
    if not isinstance(prompt, str) or not 1 <= len(prompt) <= 1800:
        raise ValueError("Invalid shot prompt")
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("Invalid seed")
    if not isinstance(image, str) or not re.fullmatch(r"[0-9a-f]{64}\.png", image):
        raise ValueError("Expected a content-addressed PNG basename")
    out = {}
    def n(i, cls, **inputs):
        out[str(i)] = {"class_type": cls, "inputs": inputs}
    def l(i, slot=0):
        return [str(i), slot]
    n(395, "LoadImage", image=image)
    n(384, "UNETLoader", unet_name=WEIGHTS["transformer"], weight_dtype="default")
    n(385, "VAELoader", vae_name=WEIGHTS["video_vae"])
    n(386, "VAELoader", vae_name=WEIGHTS["audio_vae"])
    n(387, "CLIPLoader", clip_name=WEIGHTS["text"], type="ltxv", device="default")
    n(364, "CLIPTextEncode", text=prompt, clip=l(387))
    n(373, "CLIPTextEncode", text=NEGATIVE, clip=l(387))
    n(365, "LTXVConditioning", positive=l(364), negative=l(373), frame_rate=24.0)
    n(350, "LTXVPreprocess", image=l(395), img_compression=18)
    n(356, "EmptyLTXVLatentVideo", width=640, height=384, length=49, batch_size=1)
    n(357, "LTXVImgToVideoInplace", vae=l(385), image=l(350), latent=l(356), strength=.7, bypass=False)
    n(366, "LTXVEmptyLatentAudio", frames_number=49, frame_rate=24, batch_size=1, audio_vae=l(386))
    n(377, "LTXVConcatAVLatent", video_latent=l(357), audio_latent=l(366))
    n(339, "RandomNoise", noise_seed=seed)
    n(352, "KSamplerSelect", sampler_name="euler_ancestral")
    n(397, "ManualSigmas", sigmas="1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0")
    n(388, "LTXVDualCFGGuider", model=l(384), positive=l(365), negative=l(365,1), video_cfg=1., audio_cfg=1.)
    n(344, "SamplerCustomAdvanced", noise=l(339), guider=l(388), sampler=l(352), sigmas=l(397), latent_image=l(377))
    n(367, "LTXVSeparateAVLatent", av_latent=l(344))
    n(371, "LatentUpscaleModelLoader", model_name=WEIGHTS["upscale"])
    n(348, "LTXVLatentUpsampler", samples=l(367), upscale_model=l(371), vae=l(385))
    n(349, "LTXVImgToVideoInplace", vae=l(385), image=l(350), latent=l(348), strength=1., bypass=False)
    n(340, "LTXVConcatAVLatent", video_latent=l(349), audio_latent=l(367,1))
    n(338, "RandomNoise", noise_seed=seed)
    n(396, "ManualSigmas", sigmas="0.85, 0.7250, 0.4219, 0.0")
    n(391, "LTXVDualCFGGuider", model=l(384), positive=l(365), negative=l(365,1), video_cfg=1., audio_cfg=1.)
    n(341, "KSamplerSelect", sampler_name="euler_ancestral")
    n(368, "SamplerCustomAdvanced", noise=l(338), guider=l(391), sampler=l(341), sigmas=l(396), latent_image=l(340))
    n(369, "LTXVSeparateAVLatent", av_latent=l(368))
    n(374, "VAEDecodeTiled", samples=l(369), vae=l(385), tile_size=256, overlap=64, temporal_size=32, temporal_overlap=8)
    n(358, "LTXVAudioVAEDecode", samples=l(369,1), audio_vae=l(386))
    n(370, "CreateVideo", images=l(374), audio=l(358), fps=24.)
    n(75, "SaveVideo", video=l(370), filename_prefix="ltx25_" + image[:16], format="auto", codec="auto")
    return out


def _last_frame(source, expected_sha):
    data = video_asset._read(Path(source))
    if worker._digest(data) != expected_sha:
        raise ValueError("Reviewed predecessor video hash mismatch")
    with tempfile.TemporaryDirectory(prefix="ltx25-anchor-") as tmp:
        path = Path(tmp)/"source.mp4"
        path.write_bytes(data)
        args = ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe", "-f", "mov",
                "-select_streams", "v:0", "-count_frames", "-show_entries",
                "stream=width,height,avg_frame_rate,nb_read_frames:stream_side_data=rotation",
                "-of", "json", str(path)]
        v = json.loads(subprocess.run(args, capture_output=True, text=True, check=True, timeout=30).stdout)["streams"][0]
        if ((v["width"],v["height"]) != SIZE or v["avg_frame_rate"] != "24/1"
                or int(v.get("nb_read_frames",0)) != 49
                or any(x.get("rotation",0) for x in v.get("side_data_list",[]))):
            raise ValueError("Predecessor must match native 1280x768/24fps/49-frame profile")
        args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
                "-f", "mov", "-threads", "1", "-i", str(path), "-map", "0:v:0",
                "-an", "-sn", "-dn", "-filter_threads", "1", "-vf", "select=eq(n\\,48),format=rgb24",
                "-frames:v", "1", "-c:v", "png", "-threads", "1", "-f", "image2pipe", "pipe:1"]
        raw = subprocess.run(args, capture_output=True, check=True, timeout=30).stdout
        im, ext = visual_asset._decode(raw)
        if im.size != SIZE or ext != "png":
            raise ValueError("Could not decode exact last frame")
        return raw


def _scene(direction, scene_id):
    d = prepare(direction)
    if d["format"] != "landscape":
        raise ValueError("Only approved landscape geometry is supported")
    s = next((x for x in d["scenes"] if x["scene_id"] == scene_id), None)
    if not s or not s.get("motion_required") or s["seconds"] != 2:
        raise ValueError("Use a directed two-second motion beat")
    return d, s


def load_bundle(bundle):
    bundle = Path(bundle)
    worker._local()
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("Expected a private shot bundle")
    j = worker._json(bundle/"job.json")
    if not isinstance(j,dict) or set(j) != {"version","profile","scene_id","direction_sha256",
            "anchor_sha256","prompt","seed","predecessor","status","job_sha256"}:
        raise ValueError("Invalid bundle fields")
    if (type(j["version"]) is not int or j["version"] != 1
            or not isinstance(j["scene_id"],str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",j["scene_id"])
            or any(not isinstance(j[k],str) or not worker.HEX.fullmatch(j[k])
                   for k in ("anchor_sha256","direction_sha256","job_sha256"))
            or j["status"] != "awaiting_render_and_visual_review"):
        raise ValueError("Invalid bundle identity")
    base = {k:v for k,v in j.items() if k != "job_sha256"}
    if (j.get("job_sha256") != worker._digest(worker._canonical(base))
            or j.get("profile") != PROFILE["id"]):
        raise ValueError("Bundle identity mismatch")
    anchor = visual_asset._read(bundle/(j["anchor_sha256"]+".png"))
    if worker._digest(anchor) != j["anchor_sha256"]:
        raise ValueError("Anchor changed")
    im, ext = visual_asset._decode(anchor)
    if im.size != SIZE or ext != "png":
        raise ValueError("Anchor geometry mismatch")
    g = worker._json(bundle/"graph.json")
    if g != graph(j["prompt"],j["seed"],j["anchor_sha256"]+".png"):
        raise ValueError("Graph changed")
    return j


def package(direction, scene_id, destination, *, keyframe=None, predecessor=None,
            reviewed_video=None, reviewed_sha256=None, seed=42, exact_prompt=None, expected_anchor_sha=None):
    """First shot uses a still; subsequent shots require reviewed predecessor bytes."""
    worker._local()
    d, s = _scene(direction, scene_id)
    ids = [x["scene_id"] for x in d["scenes"]]
    direction_sha = worker._digest(worker._canonical(d))
    previous = None
    if predecessor is None:
        if ids[0] != scene_id or keyframe is None or reviewed_video is not None or reviewed_sha256 is not None:
            raise ValueError("First shot requires the initial reviewed keyframe")
        im, _ = visual_asset._decode(visual_asset._read(Path(keyframe)))
        if min(im.width/SIZE[0],im.height/SIZE[1]) < 1:
            raise ValueError("Initial keyframe must cover native geometry without upscaling")
        import io
        buf=io.BytesIO()
        ImageOps.fit(im,SIZE,method=Image.Resampling.LANCZOS).save(buf,format="PNG")
        anchor=buf.getvalue()
    else:
        if keyframe is not None or reviewed_video is None or not isinstance(reviewed_sha256,str) or not worker.HEX.fullmatch(reviewed_sha256):
            raise ValueError("Continuation requires explicit reviewed MP4 and SHA-256")
        p = load_bundle(predecessor)
        i = ids.index(scene_id)
        if i == 0 or p["scene_id"] != ids[i-1] or p["direction_sha256"] != direction_sha:
            raise ValueError("Predecessor must be the immediately preceding scene in the same direction")
        anchor = _last_frame(reviewed_video,reviewed_sha256)
        previous = {"job_sha256":p["job_sha256"], "video_sha256":reviewed_sha256, "frame_index":48,
                    "review":"operator_attested_not_independently_verified"}
    digest=worker._digest(anchor)
    if expected_anchor_sha is not None and digest != expected_anchor_sha:
        raise ValueError("Normalized benchmark anchor SHA mismatch; hold before GPU generation")
    prompt=(f"{s['subject']} {s['action']} in {s['setting']}. {s['visual_beat']} {s['motion_intent']} "
            f"Continuity: {d['style']}. Continue from the provided image with stable identity, wardrobe, "
            "props, environment, lighting and natural action. One cinematic shot. No text, logos or music.")
    if exact_prompt is not None:
        if previous is not None:
            raise ValueError("Exact benchmark prompt only allowed for an initial shot")
        prompt=exact_prompt
    g=graph(prompt,seed,digest+".png")
    job={"version":1,"profile":PROFILE["id"],"scene_id":scene_id,"direction_sha256":direction_sha,
         "anchor_sha256":digest,"prompt":prompt,"seed":seed,"predecessor":previous,
         "status":"awaiting_render_and_visual_review"}
    job["job_sha256"]=worker._digest(worker._canonical(job))
    dest=Path(destination)
    dest.mkdir(mode=0o700,exist_ok=False)
    try:
        (dest/(digest+".png")).write_bytes(anchor)
        worker._write(dest/"graph.json",g)
        worker._write(dest/"job.json",job)
        load_bundle(dest)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return job


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("direction",type=Path); p.add_argument("scene_id"); p.add_argument("destination",type=Path)
    p.add_argument("--keyframe",type=Path);p.add_argument("--predecessor",type=Path)
    p.add_argument("--reviewed-video",type=Path);p.add_argument("--reviewed-sha256")
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--exact-prompt",help="Explicit initial-shot prompt for controlled benchmark comparison")
    p.add_argument("--expected-anchor-sha",help="Optional exact normalized PNG SHA for comparison")
    a=p.parse_args()
    print(json.dumps(package(worker._json(a.direction),a.scene_id,a.destination,keyframe=a.keyframe,
                             predecessor=a.predecessor,reviewed_video=a.reviewed_video,
                             reviewed_sha256=a.reviewed_sha256,seed=a.seed,exact_prompt=a.exact_prompt,expected_anchor_sha=a.expected_anchor_sha),indent=2))


if __name__ == "__main__":
    main()
