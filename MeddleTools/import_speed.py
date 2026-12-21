import contextlib
import importlib

import bpy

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
