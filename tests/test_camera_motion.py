import importlib.util
from pathlib import Path
from unittest.mock import MagicMock
import pytest

spec = importlib.util.spec_from_file_location("camera_motion", Path(__file__).resolve().parents[1] / "tools" / "camera_motion.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

@pytest.mark.parametrize("target", [(0,0,1), (2,3,4), (-1,2,0)])
def test_generic_camera_path(target):
    scene, camera, aim = MagicMock(), MagicMock(), MagicMock()
    module.apply_camera_path(scene, camera, aim, [(0,(1,2,3),target,50),(1,(3,2,1),target,65)],18)
    assert [c.args[0] for c in scene.frame_set.call_args_list] == [1,36]
    assert camera.data.lens == 65
    assert aim.call_count == 2

def test_invalid_path():
    with pytest.raises(ValueError):
        module.apply_camera_path(None,None,None,[(0,(0,0,0),(0,0,1),50)],18)
