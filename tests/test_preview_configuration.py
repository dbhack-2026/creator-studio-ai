from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_native_demo_does_not_require_optional_finisher():
    workflow = (ROOT / ".github/workflows/licensed-preview.yml").read_text()
    assert '--finish --multi-shot' not in workflow
    assert ' / "final.mp4"' in workflow
    assert 'inspect_audio(p)' in workflow
    assert 'require_preview_visual_milestone(report' in workflow
    assert 'No verified licensed footage selected' not in workflow

def test_ubuntu_blender_does_not_require_oidn():
    script = (ROOT / "tools/studio_render.py").read_text()
    assert "scene.cycles.use_denoising=False" in script
    assert "scene.render.threads=2" in script
