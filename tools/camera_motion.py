"""Topic-independent Blender camera keyframe application."""

def apply_camera_path(scene, camera, aim, keyframes, fps):
    if fps not in (12, 18) or len(keyframes) < 2:
        raise ValueError("Invalid bounded camera path")
    frames = [1 + round(t * (2 * fps - 1)) for t, _, _, _ in keyframes]
    if frames != sorted(set(frames)) or frames[0] != 1 or frames[-1] != 2 * fps:
        raise ValueError("Camera path must span two seconds")
    for frame, (_, location, target, focal) in zip(frames, keyframes):
        scene.frame_set(frame)
        camera.location = location
        aim(camera, target)
        camera.data.lens = focal
        camera.keyframe_insert(data_path="location", frame=frame)
        camera.keyframe_insert(data_path="rotation_euler", frame=frame)
        camera.data.keyframe_insert(data_path="lens", frame=frame)
