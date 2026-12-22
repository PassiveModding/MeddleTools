import contextlib
import importlib

import bpy

# selecting tens of thousands of objects makes the viewport crawl
LARGE_IMPORT_NODES = 5000

# the importer parents each mesh to a temporary object and deletes it again. Deleting an id costs time proportional to
# every id in the file, so thousands of meshes turn quadratic. Vertex groups and shape keys live on the mesh, so one
# temporary object can serve every mesh.
TEMP_OBJECT_PREFIX = "##gltf-import:tmp-object"


class _SharedTempObject:
    def __init__(self, objects):
        self._objects = objects
        self.temp = None

    def new(self, name, data):
        if not name.startswith(TEMP_OBJECT_PREFIX):
            return self._objects.new(name, data)

        if self.temp is None:
            self.temp = self._objects.new(name, data)
        else:
            self.temp.data = data

        return self.temp

    def remove(self, obj, *args, **kwargs):
        if obj is not self.temp:
            self._objects.remove(obj, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._objects, name)


class _SharedData:
    def __init__(self, data, objects):
        self._data = data
        self.objects = objects

    def __getattr__(self, name):
        return getattr(self._data, name)


class _SharedBpy:
    def __init__(self, objects):
        self._bpy = bpy
        self.data = _SharedData(bpy.data, objects)

    def __getattr__(self, name):
        return getattr(self._bpy, name)


@contextlib.contextmanager
def shared_temp_object():
    """Makes the importer reuse one temporary object for all meshes instead of creating and deleting one each"""
    try:
        module = importlib.import_module("io_scene_gltf2.blender.imp.mesh")
    except ImportError:
        module = None

    if module is None or not hasattr(module, "bpy"):
        yield
        return

    shared = _SharedTempObject(bpy.data.objects)
    original = module.bpy
    module.bpy = _SharedBpy(shared)
    try:
        yield
    finally:
        module.bpy = original
        if shared.temp is not None:
            bpy.data.objects.remove(shared.temp)


@contextlib.contextmanager
def fast_deselect():
    """Makes the importer deselect through the view layer instead of the select_all operator, which walks the whole scene"""
    try:
        scene_module = importlib.import_module("io_scene_gltf2.blender.imp.scene")
        vnode_module = importlib.import_module("io_scene_gltf2.blender.imp.vnode")
    except ImportError:
        scene_module = None

    blender_scene = getattr(scene_module, "BlenderScene", None)
    if blender_scene is None or not hasattr(blender_scene, "select_imported_objects"):
        yield
        return

    original = blender_scene.__dict__["select_imported_objects"]

    def select_imported_objects(gltf):
        for obj in list(bpy.context.view_layer.objects.selected):
            obj.select_set(False)

        if len(gltf.vnodes) > LARGE_IMPORT_NODES:
            return

        for vnode in gltf.vnodes.values():
            if vnode.type == vnode_module.VNode.Object:
                vnode.blender_object.select_set(state=True)

    blender_scene.select_imported_objects = staticmethod(select_imported_objects)
    try:
        yield
    finally:
        blender_scene.select_imported_objects = original


class _MeshLookup:
    def __init__(self, meshes):
        self._meshes = meshes
        self._cache = {}

    def __getitem__(self, key):
        if isinstance(key, str):
            mesh = self._cache.get(key)
            if mesh is None:
                mesh = self._cache[key] = self._meshes[key]
            return mesh

        return self._meshes[key]

    def __getattr__(self, name):
        return getattr(self._meshes, name)


class _CachedMeshData:
    def __init__(self):
        self.meshes = _MeshLookup(bpy.data.meshes)

    def __getattr__(self, name):
        return getattr(bpy.data, name)


class _CachedMeshBpy:
    def __init__(self):
        self.data = _CachedMeshData()

    def __getattr__(self, name):
        return getattr(bpy, name)


@contextlib.contextmanager
def cached_mesh_lookup():
    """Makes the importer find the meshes it already created through a dict, bpy.data.meshes[name] scans every mesh"""
    try:
        module = importlib.import_module("io_scene_gltf2.blender.imp.node")
    except ImportError:
        module = None

    if module is None or not hasattr(module, "bpy"):
        yield
        return

    original = module.bpy
    module.bpy = _CachedMeshBpy()
    try:
        yield
    finally:
        module.bpy = original


@contextlib.contextmanager
def faster_gltf_import():
    with contextlib.ExitStack() as stack:
        stack.enter_context(shared_temp_object())
        stack.enter_context(fast_deselect())
        stack.enter_context(cached_mesh_lookup())
        yield
