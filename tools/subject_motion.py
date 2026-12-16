"""Bounded object-space animation for authored Blender scenes, not camera moves."""
import math
from contextlib import contextmanager


def validate_keyframes(keyframes, fps):
    if fps not in (12, 18) or not 2 <= len(keyframes) <= 8:
        raise ValueError("Invalid subject motion profile")
    frames = [1 + round(t * (2 * fps - 1)) for t, _, _ in keyframes]
    if frames != sorted(set(frames)) or frames[0] != 1 or frames[-1] != 2 * fps:
        raise ValueError("Subject path must span two seconds")
    if any(len(offset) != 3 or len(rotation) != 3 or
           any(not math.isfinite(v) or abs(v) > 3 for v in (*offset, *rotation))
           for _, offset, rotation in keyframes):
        raise ValueError("Invalid subject transform")
    return frames


@contextmanager
def subject_rig(scene, objects, pivot, keyframes, fps):
    """Animate explicitly selected mesh roots; preserve their world transforms."""
    import bpy
    from mathutils import Vector
    frames = validate_keyframes(keyframes, fps)
    objects = tuple(objects)
    if not objects or any(o.type != "MESH" or o.parent is not None or
                          o.animation_data is not None for o in objects):
        raise ValueError("Expected unanimated mesh roots")
    original = [(o, o.matrix_world.copy()) for o in objects]
    old_frame = scene.frame_current
    rig = bpy.data.objects.new("Subject motion rig", None)
    scene.collection.objects.link(rig)
    rig.location = pivot
    bpy.context.view_layer.update()
    try:
        for obj, matrix in original:
            obj.parent = rig
            obj.matrix_world = matrix
        for frame, (_, offset, rotation) in zip(frames, keyframes):
            rig.location = Vector(pivot) + Vector(offset)
            rig.rotation_euler = rotation
            rig.keyframe_insert(data_path="location", frame=frame)
            rig.keyframe_insert(data_path="rotation_euler", frame=frame)
        scene.frame_set(1)
        yield
    finally:
        for obj, matrix in original:
            obj.parent = None
            obj.matrix_world = matrix
        bpy.data.objects.remove(rig, do_unlink=True)
        scene.frame_set(old_frame)


def render_subject_clip(scene, objects, pivot, keyframes, fps, prefix):
    """Keep the camera fixed; restore all render settings after this shot."""
    prior = scene.frame_start, scene.frame_end, scene.render.fps, scene.render.filepath
    try:
        scene.frame_start, scene.frame_end, scene.render.fps = 1, 2 * fps, fps
        scene.render.filepath = str(prefix)
        with subject_rig(scene, objects, pivot, keyframes, fps):
            import bpy
            bpy.ops.render.render(animation=True)
    finally:
        scene.frame_start, scene.frame_end, scene.render.fps, scene.render.filepath = prior
