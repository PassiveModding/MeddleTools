import bpy
from mathutils import Matrix, Quaternion, Vector

# glTF Y up to Blender Z up
_Y_UP_TO_Z_UP = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))

# written by Meddle on every posed bone: the local transform glTF shows at the first pose key
_POSED_LOCAL = 'posedLocal'


def _max_difference(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4))


def _posed_local(bone):
    data = bone.get(_POSED_LOCAL)
    if data is None:
        return None

    data = data.to_dict() if hasattr(data, 'to_dict') else data
    r = data['rotation']
    return Vector(data['translation']), Quaternion((r[3], r[0], r[1], r[2])).normalized(), Vector(data['scale'])


def _fcurves(action):
    if hasattr(action, 'fcurves'):
        yield from action.fcurves
        return

    # layered actions
    for layer in action.layers:
        for strip in layer.strips:
            for channelbag in strip.channelbags:
                yield from channelbag.fcurves


def _is_animated(armature):
    # only the first key is corrected, so an animation would be left with an uncorrected remainder
    action = armature.animation_data.action if armature.animation_data else None
    if action is None:
        return False
    return any(len(curve.keyframe_points) > 1 for curve in _fcurves(action))


def apply_game_pose(armatures, tolerance=1e-5):
    """Pose bones with the in-game scale composition instead of glTF's full matrix composition.

    The game composes a bone as t = pt + pr * ct, r = pr * cr, s = ps * cs (per component).
    glTF and Blender multiply full matrices, which also scales the child's translation by the
    parent scale and shears under a non-uniform parent scale. Only bones that differ from the
    game pose are touched. Returns the number of bones changed.
    """
    changed = 0
    fallback = 0
    for armature in armatures:
        if armature.type != 'ARMATURE' or _is_animated(armature):
            continue

        armature_changed, armature_fallback = _apply_to_armature(armature, tolerance)
        changed += armature_changed
        fallback += armature_fallback

    if fallback:
        print(f"Game pose scaling used the fallback on {fallback} of {changed} bone(s)")
    return changed


def _node_space_deltas(armature):
    """Per bone, the game world divided by the plain glTF world, in the space of the root bone's parent."""
    ordered = sorted(armature.data.bones, key=lambda bone: len(bone.parent_recursive))
    plain = {}
    game = {}
    deltas = {}
    for bone in ordered:
        local = _posed_local(bone)
        if local is None:
            continue

        t, r, s = local
        local_matrix = Matrix.LocRotScale(t, r, s)
        parent = bone.parent.name if bone.parent else None
        if parent is None:
            plain[bone.name] = local_matrix
            game[bone.name] = (t, r, s)
        elif parent in plain:
            plain[bone.name] = plain[parent] @ local_matrix
            pt, pr, ps = game[parent]
            game[bone.name] = (pt + pr @ t, pr @ r, Vector((ps.x * s.x, ps.y * s.y, ps.z * s.z)))
        else:
            continue

        gt, gr, gs = game[bone.name]
        deltas[bone.name] = Matrix.LocRotScale(gt, gr, gs) @ plain[bone.name].inverted_safe()
    return deltas


def _apply_to_armature(armature, tolerance):
    deltas = _node_space_deltas(armature)
    if not deltas:
        return 0, 0

    view_layer = bpy.context.view_layer
    previous_active = view_layer.objects.active
    previous_mode = armature.mode
    view_layer.objects.active = armature
    if previous_mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')

    scene = bpy.context.scene
    frame = scene.frame_current
    scene.frame_set(0)
    view_layer.update()

    changed = 0
    fallback = 0
    try:
        original = {pb.name: pb.matrix.copy() for pb in armature.pose.bones}
        # bone matrices are the glTF chain with the axis change applied, whatever the armature object holds
        to_blender = _Y_UP_TO_Z_UP
        from_blender = _Y_UP_TO_Z_UP.inverted_safe()

        ordered = sorted(armature.pose.bones, key=lambda pb: len(pb.parent_recursive))
        for pose_bone in ordered:
            name = pose_bone.name
            if name not in deltas:
                continue

            target = to_blender @ deltas[name] @ from_blender @ original[name]
            if _max_difference(pose_bone.matrix, target) <= tolerance:
                continue

            # Aligned multiplies parent and child scale per bone axis like the game does, so the bone keeps its own
            # local scale. That only holds when parent and child axes line up (the glTF bone heuristics can swap
            # them per bone), otherwise None takes the accumulated scale from the target.
            local_scale = pose_bone.scale.copy()
            pose_bone.bone.inherit_scale = 'ALIGNED'
            pose_bone.matrix = target
            view_layer.update()
            keeps_local_scale = all(abs(a - b) <= 1e-4 * max(1.0, abs(b)) for a, b in zip(pose_bone.scale, local_scale))
            if not keeps_local_scale or _max_difference(pose_bone.matrix, target) > 1e-4:
                pose_bone.bone.inherit_scale = 'NONE'
                pose_bone.matrix = target
                view_layer.update()
                fallback += 1
            changed += 1

            # the imported pose action would overwrite the basis on the next frame change
            for data_path in ('location', 'rotation_quaternion', 'scale'):
                pose_bone.keyframe_insert(data_path=data_path, frame=0)
    finally:
        scene.frame_set(frame)
        if previous_mode != 'POSE':
            bpy.ops.object.mode_set(mode=previous_mode)
        view_layer.objects.active = previous_active

    return changed, fallback
