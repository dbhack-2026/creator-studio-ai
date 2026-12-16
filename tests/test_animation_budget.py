"""Duration-aware original packaging and actual encoded cross-topic controls."""
import json
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw
from creator_studio.animation_budget import allocate_frames, plan_from_narration
from creator_studio.local_originals import package_animations
from creator_studio.engine import render
from tools.subject_motion import validate_keyframes
from test_original_continuity import voice


class AnimationBudgetTests(unittest.TestCase):
    def test_topic_independent_budget(self):
        for topics in (("battery", "volcano", "railway", "market"),
                       ("market", "railway", "volcano", "battery")):
            assets = {topic: topic for topic in topics}
            rows = [(topic, "word " * (13 if i == 0 else 5), topic)
                    for i, topic in enumerate(topics)]
            plan = plan_from_narration(assets, rows)
            self.assertEqual(sum(plan.values()), 96)
            self.assertGreater(plan[topics[0]], 30)
            self.assertTrue(all(18 <= n <= 48 for n in plan.values()))
            unrelated = plan_from_narration(assets, [("x", "word "*30, topics[0]+" unrelated")])
            self.assertEqual(set(unrelated.values()), {24})
        for value in (0, float('nan'), True, 61):
            with self.assertRaises(ValueError):
                allocate_frames({"x": value})
        with self.assertRaises(ValueError):
            allocate_frames(dict.fromkeys(range(5), 2))

    def test_frame_count_bounds(self):
        path=((0.,(0.,0.,0.),(0.,0.,0.)),(1.,(1.,0.,0.),(0.,0.,0.)))
        self.assertEqual(validate_keyframes(path,12,32), [1,32])
        for n in (True,17,49,24.5):
            with self.assertRaises(ValueError):
                validate_keyframes(path,12,n)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                package_animations(Path(d),12,[{"frame_count":48}]*4,extended=True)
            with self.assertRaises(ValueError):
                package_animations(Path(d),12,[{"frame_count":32}],extended=False)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_rendered_long_beat_cross_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for i,topic in enumerate(('battery technology','volcanic eruption','mountain railway')):
                results=[]
                assets={topic:topic,"secondary":"secondary asset","context":"context asset","detail":"detail asset"}
                narration=topic+" is the focus of this scene and its motion must remain visible."
                rows=[(topic,narration,topic)]+[(name,"Five words describe this asset.",tag) for name,tag in list(assets.items())[1:]]
                allocation=plan_from_narration(assets,rows)
                self.assertEqual(sum(allocation.values()),96)
                self.assertGreater(allocation[topic],30)
                for count in (24,allocation[topic]):
                    media=root/f'{i}-{count}'; media.mkdir(); (media/'animation').mkdir()
                    # Same object path and composition, animated through differing frame counts.
                    rng=random.Random(120+i)
                    base=Image.new("L",(192,192),40)
                    d=ImageDraw.Draw(base)
                    for _ in range(180):
                        x,y=rng.randrange(192),rng.randrange(192)
                        d.rectangle((x,y,x+rng.randrange(4,14),y+rng.randrange(4,14)),fill=rng.randrange(60,160))
                    for f in range(count):
                        x=round(32+112*f/(count-1))
                        im=base.copy()
                        draw=ImageDraw.Draw(im)
                        if i==0:
                            draw.rounded_rectangle((x,68,x+40,115),radius=5,fill=245)
                        elif i==1:
                            draw.ellipse((x,65,x+47,118),fill=235)
                        else:
                            draw.rectangle((x,72,x+54,114),fill=250)
                        im.save(media/'animation'/f'asset-{f+1:04d}.png')
                    item={'file':'still.png','source':'original:'+topic,'photographer':'Fixture',
                          'license':'original','visual_type':'studio_3d','tags':topic}
                    (media/'manifest.json').write_text(json.dumps([item]))
                    package_animations(media,12,[{'asset_id':item['source'],'prefix':'asset-','frame_count':count}],extended=True)
                    env={'CREATOR_CLOUD':'0','CREATOR_COMMONS':'0','CREATOR_ARCHIVE':'0','CREATOR_OPENVERSE':'0',
                         'CREATOR_LOCAL_MEDIA':'','CREATOR_STUDIO_MEDIA':str(media),'CREATOR_SEMANTIC_MODEL':'',
                         'CREATOR_MOTION_SELECTION':'0','CREATOR_PREFER_STUDIO_MOTION':'0',
                         'CREATOR_CONTINUOUS_ORIGINAL_MOTION':'1'}
                    spec={'title':topic,'format':'landscape','stock':True,'scenes':[{'query':topic,'heading':topic,'narration':narration}]}
                    with patch.dict(os.environ,env),patch('creator_studio.engine.speak',voice), \
                         patch('creator_studio.engine.search_stock',return_value=[]),patch('creator_studio.engine.pexels.discover',return_value=[]):
                        report=render(spec,root/f'out-{i}-{count}',360)
                    results.append(report)
                before,after=results
                self.assertEqual(before['credits'],after['credits'])
                self.assertAlmostEqual(before['duration'],after['duration'],delta=.1)
                self.assertEqual(before['visual_sources'][0]['playback_plan']['planned_hold_seconds'],1)
                self.assertEqual(after['visual_sources'][0]['playback_plan']['planned_hold_seconds'],0)
                self.assertEqual(after['continuity_review']['jump_count'],0)
                self.assertGreater(after['frame_motion_review']['candidate_seconds'],before['frame_motion_review']['candidate_seconds'])
                print(topic,'motion',before['frame_motion_review']['candidate_seconds'],'->',after['frame_motion_review']['candidate_seconds'],flush=True)
