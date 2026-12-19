"""Cross-topic caption grouping and actual libass export regression controls."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from creator_studio.engine import captions_for, timed_captions
from creator_studio.caption_audit import audit_captions
from creator_studio.storycraft import caption_blocks, caption_text
from creator_studio.quality import caption_filter


TOPICS = (
    "The phone may remain useful while glasses handle a few carefully chosen tasks.",
    "Ancient rivers carved deep channels through rock and left traces in the valley.",
    "The train climbs slowly past farms and lakes before reaching the mountain village.",
    "A bond pays fixed interest while its price may move with market rates.",
)


def old_blocks(text):
    """Exact parent greedy grouping for controlled regression fixture only."""
    blocks, pending = [], []
    for word in text.split():
        if pending and (len(pending)>=6 or len(" ".join(pending+[word]))>48):
            blocks.append(pending)
            pending=[]
        pending.append(word)
        if len(pending)>=2 and word.rstrip("\"'”’)]").endswith((".", "!", "?", ";", ":")):
            blocks.append(pending)
            pending=[]
    if pending:
        blocks.append(pending)
    return blocks


class CaptionBalanceTests(unittest.TestCase):
    def test_cross_topic_no_orphans_or_word_loss(self):
        for text in TOPICS:
            with self.subTest(text=text):
                self.assertTrue(any(len(b)==1 for b in old_blocks(text)))
                blocks=caption_blocks(text,duration=4.5)
                self.assertEqual([w for b in blocks for w in b],text.split())
                self.assertTrue(all(2<=len(b)<=6 and len(" ".join(b))<=48 for b in blocks))
                self.assertTrue(all(len(b)*4.5/len(text.split())>=.85 for b in blocks))
                self.assertTrue(all(len(caption_text(b).splitlines())<=2 for b in blocks))
                cues,next_index,measured=timed_captions(text,[(text,4.5)],2.0,4.6,8)
                self.assertTrue(measured)
                self.assertEqual(next_index,8+len(cues))
                self.assertIn("00:00:02,000",cues[0])
                self.assertIn("00:00:06,500",cues[-1])
                self.assertEqual(" ".join(" ".join(c.splitlines()[2:]) for c in cues),text)

    def test_measured_chunks_preserved_and_unavoidable_singletons(self):
        text="Go. The next phrase must remain intact."
        cues,_,measured=timed_captions(text,[("Go.",.3),("The next phrase must remain intact.",2.4)],3,3,1)
        self.assertTrue(measured)
        self.assertIn("00:00:03,000 --> 00:00:03,300",cues[0])
        self.assertIn("00:00:03,300",cues[1])
        self.assertIn("00:00:05,700",cues[-1])
        self.assertEqual(caption_blocks("One."),[["One."]])
        for value in (0,-1,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                caption_blocks("word",duration=value)

    def test_wrapping_and_escaping(self):
        for words in (["The","phone","may","remain","useful"],["<tag>","{override}",r"\N","some","more","words"],
                      ["x"*60]):
            text=caption_text(words)
            self.assertTrue(all(len(l)<=26 for l in text.splitlines()))
            self.assertFalse(any(c in text for c in "<>{}\\"))
        self.assertEqual(caption_text(["The","phone","may","remain","useful"]),"The phone may\nremain useful")

    def test_independent_srt_audit_negative(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"captions.srt"
            path.write_text("1\n00:00:00,000 --> 00:00:00,300\nA\n\n2\n00:00:00,250 --> 00:00:01,100\nThis is an excessively long line\nmore\nlines\n")
            audit=audit_captions(path,1.0)
            self.assertEqual(audit["short_cue_count"],1)
            self.assertEqual(audit["single_word_count"],1)
            self.assertEqual(audit["overlap_count"],1)
            self.assertEqual(audit["out_of_bounds_count"],1)
            self.assertEqual(audit["over_line_count"],1)
            self.assertFalse(audit["speech_alignment_verified"])
            path.write_text("not a cue")
            self.assertEqual(audit_captions(path,1)["status"],"unavailable_or_invalid_srt")

    def test_actual_exported_caption_pixels(self):
        # Actual libass pixels and H264/AAC decode. Tone fixture not neural speech.
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for i,text in enumerate(TOPICS):
                with self.subTest(text=text):
                    cues,_=captions_for(text,0,4.5,1)
                    (root/"captions.srt").write_text("\n".join(cues))
                    video=root/f"caption-{i}.mp4"
                    subprocess.run(["ffmpeg","-nostdin","-y","-v","error","-f","lavfi","-i",
                                    "color=c=0x18222e:s=360x640:r=30:d=4.5","-f","lavfi","-i",
                                    "sine=frequency=440:duration=4.5","-vf",caption_filter(True),
                                    "-c:v","libx264","-threads","2","-c:a","aac","-t","4.5",str(video)],cwd=root,check=True)
                    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True)
                    audit=audit_captions(root/"captions.srt",4.5)
                    self.assertEqual(audit["status"],"measured")
                    self.assertEqual(audit["short_cue_count"],0)
                    self.assertEqual(audit["single_word_count"],0)
                    self.assertEqual(audit["overlap_count"],0)
                    self.assertEqual(audit["out_of_bounds_count"],0)
                    png=root/"frame.png"
                    subprocess.run(["ffmpeg","-v","error","-y","-ss","4.2","-i",str(video),
                                    "-frames:v","1",str(png)],check=True)
                    with Image.open(png) as im:
                        # White fill and actual position, not metadata only.
                        points=[(x,y) for y in range(im.height) for x in range(im.width)
                                if min(im.getpixel((x,y))[:3])>210]
                        self.assertGreater(len(points),20)
                        self.assertGreater(min(y for x,y in points),300)
                        self.assertLess(max(y for x,y in points),600)
                        print("caption fixture",i,"white text pixels",len(points),"y",min(y for x,y in points),max(y for x,y in points),flush=True)

