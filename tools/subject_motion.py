"""Bounded object-space animation for authored Blender scenes, not camera moves."""
import math
from contextlib import contextmanager


def validate_keyframes(keyframes, fps, frame_count=None):
    if fps not in (12, 18) or not 2 <= len(keyframes) <= 8:
        raise ValueError("Invalid subject motion profile")
    frame_count = 2*fps if frame_count is None else frame_count
    if type(frame_count) is not int or not 18 <= frame_count <= 48 or (fps != 12 and frame_count != 2*fps):
        raise ValueError("Invalid subject frame count")
    frames = [1 + round(t * (frame_count - 1)) for t, _, _ in keyframes]
    if frames != sorted(set(frames)) or frames[0] != 1 or frames[-1] != frame_count:
        raise ValueError("Subject path must span the clip")
    if any(len(offset) != 3 or len(rotation) != 3 or
           any(not math.isfinite(v) or abs(v) > 3 for v in (*offset, *rotation))
           for _, offset, rotation in keyframes):
        raise ValueError("Invalid subject transform")
    return frames


@contextmanager
def subject_rig(scene, objects, pivot, keyframes, fps, frame_count=None):
    """Animate explicitly selected mesh roots; preserve their world transforms."""
    import bpy
    from mathutils import Vector
    frames = validate_keyframes(keyframes, fps, frame_count)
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


def render_subject_clip(scene, objects, pivot, keyframes, fps, prefix, frame_count=None):
    """Keep the camera fixed; restore all render settings after this shot."""
    frame_count = 2*fps if frame_count is None else frame_count
    validate_keyframes(keyframes, fps, frame_count)
    prior = scene.frame_start, scene.frame_end, scene.render.fps, scene.render.filepath
    try:
        scene.frame_start, scene.frame_end, scene.render.fps = 1, frame_count, fps
        scene.render.filepath = str(prefix)
        with subject_rig(scene, objects, pivot, keyframes, fps, frame_count):
            import bpy
            bpy.ops.render.render(animation=True)
    finally:
        scene.frame_start, scene.frame_end, scene.render.fps, scene.render.filepath = prior
