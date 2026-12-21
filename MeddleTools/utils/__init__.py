from .instance_meshes import InstanceMeshes
from .find_properties import FindProperties
from .boost_lights import BoostLights
from .join_by_material import JoinByMaterial
from .join_by_distance import JoinByDistance
from .purge_unused import PurgeUnused
from .clean_bone_heirarchy import CleanBoneHierarchy, clean_bone_hierarchy
from .import_animation_gltf import ImportAnimationGLTF
from .delete_empty_vertex_groups import DeleteEmptyVertexGroups, remove_empty_vertex_groups
from .join_meshes_to_parent import JoinMeshesToParent
from .delete_unused_uv_maps import DeleteUnusedUvMaps
from .remove_bones_by_prefix import RemoveBonesByPrefix
from .set_render_defaults import SetCyclesDefaults, SetCameraCulling
from .reparent_to_empty import ReparentToEmpty
from .fix_bone_display_scale import FixOversizedBones, fix_oversized_bone_display
from .game_pose import apply_game_pose


classes = [
    FindProperties,
    BoostLights,
    JoinByMaterial,
    JoinByDistance,
    PurgeUnused,
    CleanBoneHierarchy,
    ImportAnimationGLTF,
    DeleteEmptyVertexGroups,
    JoinMeshesToParent,
    DeleteUnusedUvMaps,
    RemoveBonesByPrefix,
    SetCyclesDefaults,
    SetCameraCulling,
    InstanceMeshes,
    ReparentToEmpty,
    FixOversizedBones,
]
