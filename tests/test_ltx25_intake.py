import copy
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from creator_studio import ltx25_story as ltx, ltx25_intake as intake


def frame(step):
    # Synthetic native-pixel test fixture; not generated or editorial footage.
    im = Image.new('RGB', ltx.SIZE, (140, 160, 175))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 555, 1279, 767), fill=(105, 108, 108))
    for x in (50, 200, 1050, 1200):
        draw.rectangle((x, 30, x+55, 555), fill=(70, 85, 90))
    x = 260+step*7
    draw.rectangle((x, 300, x+210, 510), fill=(30, 45, 65))
    draw.rectangle((x+20, 320, x+190, 410), fill=(220, 210, 175))
    draw.ellipse((x+15, 465, x+75, 525), fill=(15, 15, 15))
    draw.ellipse((x+140, 465, x+200, 525), fill=(15, 15, 15))
    return im


def encode(path, start, count=49):
    args = ['ffmpeg','-v','error','-f','rawvideo','-pixel_format','rgb24',
            '-video_size','1280x768','-framerate','24','-i','pipe:0','-an',
            '-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',str(path)]
    proc = subprocess.Popen(args, stdin=subprocess.PIPE)
    try:
        for n in range(count):
            proc.stdin.write(frame(start+n).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=30):
            raise RuntimeError('Fixture encoding failed')
    finally:
        if proc.poll() is None:
            proc.kill(); proc.wait()


class IntakeTests(unittest.TestCase):
    def test_real_encoded_chain_and_fail_closed_cases(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
                'CREATOR_CLOUD':'0','CREATOR_VIDEO_ROOT':str(Path(tmp)/'assets')}):
            root = Path(tmp)
            d = {'version':1,'title':'Cart passes through station','format':'landscape','style':'same cart and fixed daylight',
                 'scenes':[{'scene_id':sid,'narration':'The cart rolls onward.','subject':'Cart','action':'rolls',
                            'setting':'station','intent':'process','visual_beat':'wide view','motion_intent':'roll forward',
                            'seconds':2,'motion_required':True} for sid in ('one','two')]}
            image = root/'first.png'; frame(0).save(image)
            a, b = root/'a', root/'b'
            va, vb = root/'a.mp4', root/'b.mp4'
            ra, rb = root/'a.json', root/'b.json'
            ltx.package(d,'one',a,keyframe=image)
            encode(va,0); encode(vb,48)
            first = intake.import_result(d,a,va,ra)
            ltx.package(d,'two',b,predecessor=a,reviewed_video=va,reviewed_sha256=first['source_sha256'])
            second = intake.import_result(d,b,vb,rb)
            chain = intake.chain_bindings(d,[(a,ra),(b,rb)])
            self.assertEqual([x['scene_id'] for x in chain['bindings']],['one','two'])
            self.assertTrue(chain['boundaries'][0]['exact_decoded_tail_match'])
            self.assertFalse(chain['boundaries'][0]['semantic_continuity_verified'])
            self.assertLess(chain['boundaries'][0]['anchor_to_head_rgb_mad'], 3)
            self.assertGreaterEqual(chain['boundaries'][0]['displayed_boundary_rgb_mad'], 0)
            print('Decoded boundary evidence:', chain['boundaries'][0])
            self.assertFalse(chain['approved'])
            self.assertNotEqual(first['source_sha256'],second['source_sha256'])
            self.assertEqual(len(list((root/'assets').glob('*.mp4'))),2)
            # Native decoded profile cannot be faked by a two-second duration.
            short = root/'48.mp4'; encode(short,0,count=48)
            with self.assertRaisesRegex(ValueError,'49-frame profile'):
                intake.import_result(d,a,short,root/'bad.json')
            self.assertFalse((root/'bad.json').exists())
            # A different reviewed source can pass individual technical intake,
            # yet its actual anchor cannot be used for this preceding receipt.
            alternate = root/'altered'
            ltx.package(d,'two',alternate,predecessor=a,reviewed_video=vb,reviewed_sha256=second['source_sha256'])
            alt_receipt = root/'alternate.json'
            intake.import_result(d,alternate,vb,alt_receipt)
            with self.assertRaisesRegex(ValueError,'Incoming anchor'):
                intake.chain_bindings(d,[(a,ra),(alternate,alt_receipt)])
            self.assertEqual(len(list((root/'assets').glob('*.mp4'))),2)
            with self.assertRaisesRegex(ValueError,'narrative order'):
                intake.chain_bindings(d,[(b,rb),(a,ra)])
            drift = copy.deepcopy(d); drift['style']='Night'
            with self.assertRaisesRegex(ValueError,'current direction'):
                intake.chain_bindings(drift,[(a,ra),(b,rb)])
            # Receipt claiming editorial approval cannot bypass the review state.
            forged = json.loads(rb.read_text()); forged['approved']=True
            rb.write_text(json.dumps(forged))
            with self.assertRaisesRegex(ValueError,'review state'):
                intake.chain_bindings(d,[(a,ra),(b,rb)])
            with patch.dict(os.environ,{'CREATOR_CLOUD':'1'}), self.assertRaises(ValueError):
                intake.chain_bindings(d,[(a,ra),(b,rb)])
