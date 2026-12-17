import subprocess
import shutil
import pytest
from creator_studio.audio_mix import mix_filter

@pytest.mark.skipif(not shutil.which("ffmpeg"),reason="ffmpeg required")
def test_ducking_filter_executes(tmp_path):
    out=tmp_path/"mix.wav"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=frequency=440:duration=2",
        "-f","lavfi","-i","sine=frequency=220:duration=2","-filter_complex",mix_filter(2),
        "-map","[out]",str(out)],check=True,timeout=30)
    assert out.stat().st_size > 1000


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),reason="multimedia tools required")
def test_encoded_overshoot_repair_preserves_video(tmp_path):
    import hashlib
    import math
    import random
    import struct
    import wave
    from creator_studio.audio_mix import repair_encoded_peak
    from creator_studio.quality import inspect_audio

    rng=random.Random(2)
    rate=48000
    seconds=6
    def voice(t):
        transient=(.85*math.sin(2*math.pi*3100*t)+.11*rng.uniform(-1,1)
                   if .22<t%1<.231 else 0)
        return (.105+.025*math.sin(t*4))*math.sin(2*math.pi*135*t)+transient
    def wav(path,fn):
        with wave.open(str(path),"wb") as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate)
            f.writeframes(b"".join(struct.pack("<h",max(-32767,min(32767,round(32767*fn(i/rate)))))
                                  for i in range(rate*seconds)))
    def ff(*args):
        subprocess.run(["ffmpeg","-nostdin","-v","error",*map(str,args)],check=True,timeout=40)
    speech, music = tmp_path/"voice.wav",tmp_path/"music.wav"
    wav(speech,voice)
    wav(music,lambda t:.1*math.sin(2*math.pi*220*t))
    joined,final=tmp_path/"joined.mp4",tmp_path/"final.mp4"
    ff("-f","lavfi","-i","color=c=navy:s=160x284:r=30:d=6","-i",speech,
       "-c:v","libx264","-threads","2","-c:a","aac","-ar","48000","-ac","1","-shortest",joined)
    ff("-i",joined,"-i",music,"-filter_complex",mix_filter(seconds),
       "-map","0:v:0","-map","[out]","-c:v","copy","-c:a","aac","-ar","48000","-ac","1",final)
    before=inspect_audio(final)
    if before["passes"]:
        # Encoder/FFmpeg versions vary: deliberately stress an otherwise valid
        # encoded mix to exercise the measured over-peak branch on those builds.
        stressed=tmp_path/"stressed.mp4"
        ff("-i",final,"-map","0:v:0","-map","0:a:0","-c:v","copy",
           "-af","volume=3dB","-c:a","aac",stressed)
        stressed.replace(final)
        before=inspect_audio(final)
    assert -20 <= before["integrated_lufs"] <= -12
    assert before["true_peak_dbtp"] > -.5
    def video_digest():
        return hashlib.sha256(subprocess.check_output(["ffmpeg","-v","error","-i",str(final),
                    "-map","0:v:0","-c","copy","-f","h264","-"],timeout=30)).hexdigest()
    digest=video_digest()
    result=repair_encoded_peak(final,joined,music,seconds,160,284)
    assert result["status"]=="repaired", result
    assert inspect_audio(final)["passes"]
    assert video_digest()==digest
    ff("-xerror","-i",final,"-f","null","-")
    data=final.read_bytes()
    assert repair_encoded_peak(final,joined,music,seconds,160,284)["status"]=="unchanged"
    assert final.read_bytes()==data
    assert not list(tmp_path.glob("peak-repair-*"))


@pytest.mark.skipif(not shutil.which("ffmpeg"),reason="ffmpeg required")
def test_silent_audio_is_not_accepted_or_changed(tmp_path):
    from creator_studio.audio_mix import repair_encoded_peak
    final=tmp_path/"silent.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=s=160x284:r=30:d=2",
                    "-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","2",
                    "-c:v","libx264","-c:a","aac",str(final)],check=True,timeout=30)
    data=final.read_bytes()
    result=repair_encoded_peak(final,final,None,2,160,284)
    assert result["status"]=="not_eligible"
    assert not result["before"]["passes"]
    assert final.read_bytes()==data
