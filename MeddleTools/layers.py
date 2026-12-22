import bpy

LAYER_KEY = "MeddleLayer"
LAYER_PREFIX = "Layer: "

TEMPLATE_KEY = "MeddleTemplate"
INSTANCE_KEY = "MeddleInstance"

# blender stores one object name in 63 bytes
NAME_LIMIT = 63

LAYERS_COLLECTION = "Layers"
MODELS_COLLECTION = "Models"
LAYERS_ROOT_KEY = "MeddleLayers"

# name prefix of a zone's root nodes -> collection they are grouped into
PREFIX_GROUPS = (
    ("Decal_", "Decals"),
    ("Light_", "Lights"),
    ("EnvLighting_", "Lights"),
    ("SharedGroup_", "SharedGroups"),
    ("Housing_", "Housing"),
    ("BgPart_", "BgParts"),
    ("Terrain_", "Terrain"),
    ("Grass_", "Grass"),
    ("GrassBlades_", "GrassBlades"),
)


def find_layers_root():
    collection = bpy.data.collections.get(LAYERS_COLLECTION)
    return collection if collection is not None and collection.get(LAYERS_ROOT_KEY) else None


def ensure_child(parent, name):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)

    if collection.name not in parent.children:
        parent.children.link(collection)

    return collection


def layer_properties(obj):
    value = obj.get(LAYER_KEY)
    if value is None:
        return None

    try:
        info = value.to_dict()
    except AttributeError:
        return None

    if not info.get("name"):
        name = obj.name
        info["name"] = name[len(LAYER_PREFIX) :] if name.startswith(LAYER_PREFIX) else name

    return info


def prefix_group(name):
    for prefix, group in PREFIX_GROUPS:
        if name.startswith(prefix):
            return group

    return None


def template_collection_name(path):
    path = path[:-4] if path.endswith(".mdl") else path
    return path[-NAME_LIMIT:]


def assign_collections(objects, context):
    """Moves imported objects into collections: one per layout layer, one per instanced model and the usual groups by name.

    Returns (layer collection count, template collection count).
    """
    scene_collection = context.scene.collection
    active_collection = context.collection
    in_scene = set(scene_collection.objects)
    in_active = set(active_collection.objects) if active_collection != scene_collection else set()

    layers_root = None
    models_root = None
    layer_collections = {}
    template_collections = {}
    special = {}

    for obj in objects:
        info = layer_properties(obj)
        if info is not None:
            if layers_root is None:
                layers_root = ensure_child(scene_collection, LAYERS_COLLECTION)
                layers_root[LAYERS_ROOT_KEY] = True

            key = (info.get("file"), info.get("id"), info["name"])
            if key not in layer_collections:
                collection = bpy.data.collections.new(str(info["name"])[:NAME_LIMIT])
                layers_root.children.link(collection)
                collection[LAYER_KEY] = {k: v for k, v in info.items() if isinstance(v, (str, int, float, bool))}
                layer_collections[key] = collection

            special[obj] = layer_collections[key]
            continue

        template = obj.get(TEMPLATE_KEY)
        if template is not None:
            if models_root is None:
                models_root = ensure_child(scene_collection, MODELS_COLLECTION)

            collection = bpy.data.collections.new(template_collection_name(str(obj.get("ModelPath", obj.name))))
            models_root.children.link(collection)
            template_collections[str(template)] = collection
            special[obj] = collection

    groups = {}
    resolved = {}

    def group_for(name):
        group = prefix_group(name)
        if group is None:
            return None

        if group not in groups:
            groups[group] = ensure_child(scene_collection, group)

        return groups[group]

    for obj in objects:
        chain = []
        current = obj
        while True:
            if current in resolved:
                target = resolved[current]
                break

            chain.append(current)
            if current in special:
                target = special[current]
                break

            parent = current.parent
            if parent is None:
                target = group_for(current.name)
                break

            current = parent

        for item in chain:
            resolved[item] = target

    exclusive = set(layer_collections.values()) | set(template_collections.values())
    for obj in objects:
        target = resolved[obj]
        if target is None:
            continue

        target.objects.link(obj)
        if obj in in_scene:
            scene_collection.objects.unlink(obj)

        if obj in in_active and target in exclusive:
            active_collection.objects.unlink(obj)

    for obj in objects:
        key = obj.get(INSTANCE_KEY)
        if key is not None and str(key) in template_collections:
            obj.instance_type = 'COLLECTION'
            obj.instance_collection = template_collections[str(key)]

    if models_root is not None:
        layer_collection = context.view_layer.layer_collection.children.get(models_root.name)
        if layer_collection is not None:
            layer_collection.exclude = True

    return len(layer_collections), len(template_collections)


class MEDDLE_UL_layers(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "hide_viewport", text="", emboss=False, icon='HIDE_ON' if item.hide_viewport else 'HIDE_OFF')
        row.label(text=item.name)
        info = item.get(LAYER_KEY)
        file = info.get("file") if info is not None else None
        if file:
            row.label(text=str(file))


class MEDDLE_OT_layers_visibility(bpy.types.Operator):
    bl_idname = "meddle.layers_visibility"
    bl_label = "Set Layer Visibility"
    bl_description = "Show or hide every imported layer in the viewport"
    bl_options = {'REGISTER', 'UNDO'}

    visible: bpy.props.BoolProperty(default=True)  # type: ignore

    def execute(self, context):
        root = find_layers_root()
        if root is None:
            return {'CANCELLED'}

        for collection in root.children:
            collection.hide_viewport = not self.visible

        return {'FINISHED'}


class MEDDLE_OT_layers_isolate(bpy.types.Operator):
    bl_idname = "meddle.layers_isolate"
    bl_label = "Isolate Layer"
    bl_description = "Hide every layer except the selected one"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        root = find_layers_root()
        return root is not None and 0 <= context.scene.meddle_settings.active_layer_index < len(root.children)

    def execute(self, context):
        root = find_layers_root()
        active = root.children[context.scene.meddle_settings.active_layer_index]
        for collection in root.children:
            collection.hide_viewport = collection != active

        return {'FINISHED'}


class MEDDLE_PT_layers(bpy.types.Panel):
    bl_idname = "OBJECT_PT_MeddleLayersPanel"
    bl_parent_id = "OBJECT_PT_MeddlePanel"
    bl_label = "Meddle Layers"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'

    @classmethod
    def poll(cls, context):
        return find_layers_root() is not None

    def draw(self, context):
        layout = self.layout
        root = find_layers_root()

        row = layout.row(align=True)
        row.operator(MEDDLE_OT_layers_visibility.bl_idname, text="Show All", icon='HIDE_OFF').visible = True
        row.operator(MEDDLE_OT_layers_visibility.bl_idname, text="Hide All", icon='HIDE_ON').visible = False
        row.operator(MEDDLE_OT_layers_isolate.bl_idname, text="Isolate", icon='RESTRICT_SELECT_OFF')

        layout.template_list(
            "MEDDLE_UL_layers", "", root, "children", context.scene.meddle_settings, "active_layer_index", rows=8
        )


classes = [MEDDLE_UL_layers, MEDDLE_OT_layers_visibility, MEDDLE_OT_layers_isolate, MEDDLE_PT_layers]
