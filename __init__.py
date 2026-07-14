"""Global Control Panel.

A Blender add-on that lets you build a custom control panel for any animatable
property of any object — including custom (ID) properties — with full keyframe
support (insert / delete per item or in bulk), uniform scaling, color tags,
custom labels and presets.

Entry point for the Blender Extension package. Metadata lives in
``blender_manifest.toml``; this module only contains the add-on code.
"""

import bpy
import re
from bpy.props import (
    StringProperty, IntProperty, BoolProperty, FloatProperty,
    EnumProperty, PointerProperty, CollectionProperty,
)

# ========================
# Core: smart RNA path resolver
# ========================

def resolve_rna_path(obj, data_path):
    """Resolve a data path into arguments suitable for ``layout.prop``.

    Supports both standard RNA paths (``location``, ``modifiers["Subdivision"].levels``)
    and custom / ID property paths using the bracket syntax (``["my_prop"]``).
    """
    if not obj or not data_path:
        return None, None, -1

    prop_path = data_path
    index = -1

    # Extract trailing array index [N] (but not ["name"])
    match_idx = re.search(r"\[(\d+)\]$", prop_path)
    if match_idx:
        index = int(match_idx.group(1))
        prop_path = prop_path[:match_idx.start()]

    # --- Custom property at the root: ["name"] ---
    # No dot-separated parent; the bracket expression is the property identifier
    # for both layout.prop() and keyframe_insert().
    if prop_path.startswith('["') and prop_path.endswith('"]'):
        return obj, prop_path, index

    # --- Standard RNA path resolution ---
    if '.' in prop_path:
        parent_path, prop_name = prop_path.rsplit('.', 1)
        try:
            data_block = obj.path_resolve(parent_path)
        except (ValueError, AttributeError):
            return None, None, -1
    else:
        data_block = obj
        prop_name = prop_path

    return data_block, prop_name, index


def validate_property_path(obj, data_path):
    """Validate that *data_path* resolves to a readable value on *obj*.

    Returns ``True`` if the path is valid (including custom properties),
    ``False`` otherwise.
    """
    try:
        data, prop, idx = resolve_rna_path(obj, data_path)
        if not data:
            return False

        # Custom property — dictionary access
        # prop looks like '["name"]', so strip [" from front and "] from back
        if prop.startswith('["') and prop.endswith('"]'):
            key = prop[2:-2]
            val = data[key]
            if idx != -1 and isinstance(val, (list, tuple)):
                _ = val[idx]
            else:
                _ = val
        elif idx != -1:
            _ = getattr(data, prop)[idx]
        else:
            _ = getattr(data, prop)
        return True
    except Exception:
        return False


def parse_keyframe_info(raw_path):
    """Parse path info used for keyframe operations."""
    clean_path = raw_path
    index = -1

    match_idx = re.search(r"\[(\d+)\]$", raw_path)
    if match_idx:
        index = int(match_idx.group(1))
        clean_path = raw_path[:match_idx.start()]

    return clean_path, index


def _get_action_fcurves(obj):
    """Return a list of F-curves for *obj*'s animation action.

    Compatible with both Blender 4.2-4.5 (legacy ``action.fcurves``) and
    Blender 5.0+ where ``action.fcurves`` was removed in favour of the
    slotted-actions channelbag system.
    """
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return []

    action = obj.animation_data.action

    # Blender 5.0+: action.fcurves was removed — use channelbag.
    if not hasattr(action, 'fcurves'):
        try:
            from bpy_extras import anim_utils
            slot = getattr(obj.animation_data, 'action_slot', None)
            if slot is not None:
                channelbag = anim_utils.action_get_channelbag_for_slot(action, slot)
                if channelbag:
                    return list(channelbag.fcurves)
        except Exception:
            pass
        return []

    # Blender 4.2 - 4.5: legacy direct access.
    return list(action.fcurves)


def has_keyframe_at_frame(obj, data_path, frame):
    """Check whether a keyframe exists at the given frame."""
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return False

    path, index = parse_keyframe_info(data_path)

    for fcurve in _get_action_fcurves(obj):
        if fcurve.data_path == path:
            if index == -1 or fcurve.array_index == index:
                for kp in fcurve.keyframe_points:
                    if abs(kp.co[0] - frame) < 0.001:
                        return True
    return False


def get_keyframe_count(obj, data_path):
    """Return the total number of keyframes on the given property."""
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return 0

    path, index = parse_keyframe_info(data_path)
    count = 0

    for fcurve in _get_action_fcurves(obj):
        if fcurve.data_path == path:
            if index == -1 or fcurve.array_index == index:
                count += len(fcurve.keyframe_points)
    return count


# ========================
# Uniform-scale update callbacks
# ========================

def update_uniform_scale(self, context):
    """When the uniform scale value changes, sync the object's XYZ scale."""
    if self.object and self.use_uniform_scale and self.data_path == "scale":
        self.object.scale = (self.uniform_scale_factor, self.uniform_scale_factor, self.uniform_scale_factor)


def update_use_uniform_scale(self, context):
    """When uniform-scale mode is toggled on, initialise the factor from the object."""
    if self.use_uniform_scale and self.object and self.data_path == "scale":
        self.uniform_scale_factor = self.object.scale[0]


# ========================
# Data structures
# ========================

class GlobalControlItem(bpy.types.PropertyGroup):
    object: PointerProperty(type=bpy.types.Object, name="Object")
    data_path: StringProperty(name="Data Path")
    custom_label: StringProperty(name="Custom Label", default="")
    is_locked: BoolProperty(name="Locked", default=False, description="When locked, the value cannot be modified and no keyframes can be added")
    color_tag: EnumProperty(
        name="Color Tag",
        items=[
            ('NONE', 'None', '', 'BLANK1', 0),
            ('RED', 'Red', '', 'SEQUENCE_COLOR_01', 1),
            ('ORANGE', 'Orange', '', 'SEQUENCE_COLOR_02', 2),
            ('YELLOW', 'Yellow', '', 'SEQUENCE_COLOR_03', 3),
            ('GREEN', 'Green', '', 'SEQUENCE_COLOR_04', 4),
            ('BLUE', 'Blue', '', 'SEQUENCE_COLOR_05', 5),
            ('PURPLE', 'Purple', '', 'SEQUENCE_COLOR_06', 6),
        ],
        default='NONE'
    )
    # Uniform-scale related properties
    use_uniform_scale: BoolProperty(
        name="Uniform Scale",
        default=False,
        description="When enabled, XYZ scale stays at the same ratio",
        update=update_use_uniform_scale
    )
    uniform_scale_factor: FloatProperty(
        name="Uniform Scale",
        default=1.0,
        min=0.001,
        soft_min=0.1,
        soft_max=10.0,
        step=10,
        precision=3,
        update=update_uniform_scale
    )


# ========================
# Property discovery system
# ========================

_ENUM_CACHE = []
_CACHE_OBJECT_ID = None


def _enum_items_callback(self, context):
    return _ENUM_CACHE if _ENUM_CACHE else [('NONE', 'No properties available', '')]


def _is_controllable(prop):
    """Determine whether a property can be controlled."""
    return not prop.is_readonly and not prop.is_hidden


def build_property_list(root_obj, max_depth=3):
    """Build a list of controllable properties.

    Discovers standard RNA properties **and** custom (ID) properties on the
    root object.  ``max_depth`` controls how deep into collections (modifiers,
    constraints, …) the traversal goes.
    """
    items = []
    seen_ids = set()
    # Only skip internal Blender prefixes; ``use_`` / ``show_`` are useful.
    exclude_prefixes = {'rna_', 'bl_'}

    def traverse(obj, base_path, depth):
        if depth > max_depth or obj is None:
            return
        obj_id = id(obj)
        if obj_id in seen_ids:
            return
        seen_ids.add(obj_id)

        # --- Standard RNA properties ---
        try:
            properties = obj.bl_rna.properties
        except AttributeError:
            properties = []

        for prop in properties:
            identifier = prop.identifier

            if any(identifier.startswith(p) for p in exclude_prefixes):
                continue
            if not _is_controllable(prop):
                continue

            current_path = f"{base_path}.{identifier}" if base_path else identifier
            prop_type = prop.type

            if prop_type in {'FLOAT', 'INT', 'BOOLEAN'}:
                if prop.array_length > 0:
                    icon = 'COLOR' if prop.subtype == 'COLOR' else 'MESH_GRID'
                    items.append((current_path, f"● {current_path}", prop.description, icon, len(items)))
                    for i in range(min(prop.array_length, 4)):
                        items.append((f"{current_path}[{i}]", f"  └ {current_path}[{i}]", f"Component {i}", 'DOT', len(items)))
                else:
                    items.append((current_path, current_path, prop.description, 'PREFERENCES', len(items)))

            elif prop_type == 'COLLECTION' and depth < max_depth:
                try:
                    collection = getattr(obj, identifier)
                    for i, item in enumerate(collection[:5]):
                        idx_str = f'["{item.name}"]' if hasattr(item, 'name') and item.name else f'[{i}]'
                        traverse(item, f"{current_path}{idx_str}", depth + 1)
                except Exception:
                    pass

        # --- Custom (ID) properties on this object ---
        # Only at depth 0 — sub-structs rarely have ID properties.
        if depth == 0 and hasattr(root_obj, 'keys'):
            for key in list(root_obj.keys()):
                # Skip internal / hidden keys
                if key.startswith('_') or key.startswith('rna_') or key.startswith('bl_'):
                    continue
                custom_path = f'["{key}"]'
                try:
                    val = root_obj[key]
                    if isinstance(val, bool):
                        items.append((custom_path, f"◆ {key} (Custom)", f"Custom property: {key}", 'SYNTAX_OFF', len(items)))
                    elif isinstance(val, (int, float)):
                        items.append((custom_path, f"◆ {key} (Custom)", f"Custom property: {key}", 'SYNTAX_OFF', len(items)))
                    elif isinstance(val, (list, tuple)) and 0 < len(val) <= 4:
                        items.append((custom_path, f"● {key} (Custom Array)", f"Custom array property: {key}", 'SYNTAX_OFF', len(items)))
                except Exception:
                    pass

    traverse(root_obj, "", 0)

    unique = []
    added = set()
    for item in items:
        if item[0] not in added:
            unique.append(item)
            added.add(item[0])

    return unique


class GLOBAL_CONTROLS_OT_browse_properties(bpy.types.Operator):
    bl_idname = "global_controls.browse_properties"
    bl_label = "Browse Properties"
    bl_description = "Search and select an animatable property of the object"
    bl_property = "selected_path"

    selected_path: EnumProperty(items=_enum_items_callback, name="Property")

    def invoke(self, context, event):
        global _ENUM_CACHE, _CACHE_OBJECT_ID

        obj = context.scene.gc_target_object
        if not obj:
            self.report({'WARNING'}, "Please select a target object first")
            return {'CANCELLED'}

        if _CACHE_OBJECT_ID != id(obj):
            _ENUM_CACHE = build_property_list(obj)
            _CACHE_OBJECT_ID = id(obj)

        if not _ENUM_CACHE:
            self.report({'WARNING'}, "No controllable properties found")
            return {'CANCELLED'}

        return context.window_manager.invoke_search_popup(self)

    def execute(self, context):
        if self.selected_path and self.selected_path != 'NONE':
            context.scene.gc_prop_template = self.selected_path
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_refresh_cache(bpy.types.Operator):
    bl_idname = "global_controls.refresh_cache"
    bl_label = "Refresh Property Cache"
    bl_description = "Re-scan the object's properties"

    def execute(self, context):
        global _ENUM_CACHE, _CACHE_OBJECT_ID
        _ENUM_CACHE = []
        _CACHE_OBJECT_ID = None
        self.report({'INFO'}, "Cache refreshed")
        return {'FINISHED'}


# ========================
# Presets menu
# ========================

class GLOBAL_CONTROLS_MT_presets(bpy.types.Menu):
    bl_label = "Property Presets"

    def draw(self, context):
        layout = self.layout

        def add_preset(path, name, icon='NONE'):
            op = layout.operator("global_controls.set_path", text=name, icon=icon)
            op.path = path

        layout.label(text="▶ Transform", icon='OBJECT_ORIGIN')
        add_preset("location", "Location (XYZ)", 'CON_LOCLIKE')
        add_preset("location[0]", "  Location X")
        add_preset("location[1]", "  Location Y")
        add_preset("location[2]", "  Location Z")
        layout.separator()
        add_preset("rotation_euler", "Rotation (XYZ)", 'CON_ROTLIKE')
        add_preset("rotation_euler[0]", "  Rotation X")
        add_preset("rotation_euler[1]", "  Rotation Y")
        add_preset("rotation_euler[2]", "  Rotation Z")
        layout.separator()
        add_preset("scale", "Scale (XYZ) [Uniform]", 'CON_SIZELIKE')
        add_preset("scale[0]", "  Scale X")
        add_preset("scale[1]", "  Scale Y")
        add_preset("scale[2]", "  Scale Z")

        layout.separator()
        layout.label(text="▶ Visibility", icon='HIDE_OFF')
        add_preset("hide_viewport", "Hide Viewport", 'RESTRICT_VIEW_OFF')
        add_preset("hide_render", "Hide Render", 'RESTRICT_RENDER_OFF')

        layout.separator()
        layout.label(text="▶ Appearance", icon='MATERIAL')
        add_preset("color", "Object Color", 'COLOR')
        add_preset("empty_display_size", "Empty Display Size")

        layout.separator()
        layout.label(text="▶ Common Modifiers", icon='MODIFIER')
        add_preset('modifiers["Subdivision"].levels', "Subdivision Levels")
        add_preset('modifiers["Solidify"].thickness', "Solidify Thickness")
        add_preset('modifiers["Array"].count', "Array Count")

        layout.separator()
        layout.label(text="▶ Material & Custom", icon='SYNTAX_OFF')
        add_preset("active_material.diffuse_color", "Material Diffuse Color", 'COLOR')
        add_preset("active_material.roughness", "Material Roughness", 'SHADING_RENDERED')
        add_preset("active_material.metallic", "Material Metallic", 'SHADING_RENDERED')
        layout.separator()
        layout.label(text="  Custom properties: type [\"name\"]", icon='INFO')
        layout.label(text="  e.g. [\"hp\"] or [\"brightness\"]", icon='BLANK1')


class GLOBAL_CONTROLS_OT_set_path(bpy.types.Operator):
    bl_idname = "global_controls.set_path"
    bl_label = "Set Path"

    path: StringProperty()

    def execute(self, context):
        context.scene.gc_prop_template = self.path
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_use_active(bpy.types.Operator):
    bl_idname = "global_controls.use_active"
    bl_label = "Use Active Object"
    bl_description = "Set the currently active object as the target"

    def execute(self, context):
        if context.active_object:
            context.scene.gc_target_object = context.active_object
            global _CACHE_OBJECT_ID
            _CACHE_OBJECT_ID = None
            return {'FINISHED'}
        self.report({'WARNING'}, "No object selected")
        return {'CANCELLED'}


# ========================
# Keyframe operators
# ========================

class GLOBAL_CONTROLS_OT_insert_keyframe(bpy.types.Operator):
    bl_idname = "global_controls.insert_keyframe"
    bl_label = "Insert Keyframe"
    bl_description = "Insert a keyframe at the current frame"
    bl_options = {'UNDO'}

    list_index: IntProperty()

    def execute(self, context):
        try:
            item = context.scene.global_controls[self.list_index]
            obj = item.object

            if not obj:
                self.report({'ERROR'}, "Object does not exist")
                return {'CANCELLED'}

            if item.is_locked:
                self.report({'WARNING'}, "This property is locked")
                return {'CANCELLED'}

            path, index = parse_keyframe_info(item.data_path)
            obj.keyframe_insert(data_path=path, index=index)

            self.report({'INFO'}, f"✓ Keyframe inserted: {item.data_path}")
            return {'FINISHED'}

        except Exception as e:
            self.report({'ERROR'}, f"Insert failed: {e}")
            return {'CANCELLED'}


class GLOBAL_CONTROLS_OT_delete_keyframe(bpy.types.Operator):
    bl_idname = "global_controls.delete_keyframe"
    bl_label = "Delete Keyframe"
    bl_description = "Delete the keyframe at the current frame"
    bl_options = {'UNDO'}

    list_index: IntProperty()

    def execute(self, context):
        try:
            item = context.scene.global_controls[self.list_index]
            obj = item.object

            if not obj:
                self.report({'ERROR'}, "Object does not exist")
                return {'CANCELLED'}

            path, index = parse_keyframe_info(item.data_path)
            obj.keyframe_delete(data_path=path, index=index)

            self.report({'INFO'}, f"✓ Keyframe deleted: {item.data_path}")
            return {'FINISHED'}

        except Exception as e:
            self.report({'WARNING'}, f"Delete failed or no keyframe: {e}")
            return {'CANCELLED'}


class GLOBAL_CONTROLS_OT_keyframe_all(bpy.types.Operator):
    bl_idname = "global_controls.keyframe_all"
    bl_label = "Insert Keyframes (All)"
    bl_description = "Insert keyframes for all unlocked control items"
    bl_options = {'UNDO'}

    def execute(self, context):
        count = 0
        errors = 0
        for item in context.scene.global_controls:
            if item.object and not item.is_locked:
                try:
                    path, index = parse_keyframe_info(item.data_path)
                    item.object.keyframe_insert(data_path=path, index=index)
                    count += 1
                except Exception:
                    errors += 1

        msg = f"✓ Inserted {count} keyframe(s)"
        if errors:
            msg += f", {errors} failed"
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_delete_keyframe_all(bpy.types.Operator):
    bl_idname = "global_controls.delete_keyframe_all"
    bl_label = "Delete Keyframes (All)"
    bl_description = "Delete keyframes at the current frame for all control items"
    bl_options = {'UNDO'}

    def execute(self, context):
        count = 0
        for item in context.scene.global_controls:
            if item.object and not item.is_locked:
                try:
                    path, index = parse_keyframe_info(item.data_path)
                    item.object.keyframe_delete(data_path=path, index=index)
                    count += 1
                except Exception:
                    pass

        self.report({'INFO'}, f"✓ Deleted {count} keyframe(s)")
        return {'FINISHED'}


# ========================
# List management operators
# ========================

class GLOBAL_CONTROLS_OT_add(bpy.types.Operator):
    bl_idname = "global_controls.add"
    bl_label = "Add Control Item"
    bl_options = {'UNDO'}

    def execute(self, context):
        scene = context.scene
        obj = scene.gc_target_object
        path = scene.gc_prop_template.strip()

        if not obj:
            self.report({'ERROR'}, "Please select a target object")
            return {'CANCELLED'}
        if not path:
            self.report({'ERROR'}, "Please enter a property path")
            return {'CANCELLED'}

        # Validate the path (supports both RNA and custom properties)
        if not validate_property_path(obj, path):
            self.report({'ERROR'}, f"Invalid or non-existent property path: {path}")
            return {'CANCELLED'}

        # Check for duplicates
        for existing in scene.global_controls:
            if existing.object == obj and existing.data_path == path:
                self.report({'WARNING'}, "This control item already exists")
                return {'CANCELLED'}

        item = scene.global_controls.add()
        item.object = obj
        item.data_path = path

        self.report({'INFO'}, "✓ Added successfully")
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_add_selected(bpy.types.Operator):
    bl_idname = "global_controls.add_selected"
    bl_label = "Add Selected Objects"
    bl_description = "Add the current property path to all selected objects"
    bl_options = {'UNDO'}

    def execute(self, context):
        path = context.scene.gc_prop_template.strip()
        if not path:
            self.report({'ERROR'}, "Please set a property path first")
            return {'CANCELLED'}

        count = 0
        for obj in context.selected_objects:
            if not validate_property_path(obj, path):
                continue

            exists = any(
                e.object == obj and e.data_path == path
                for e in context.scene.global_controls
            )

            if not exists:
                item = context.scene.global_controls.add()
                item.object = obj
                item.data_path = path
                count += 1

        self.report({'INFO'}, f"✓ Added {count} control item(s)")
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_manage_item(bpy.types.Operator):
    bl_idname = "global_controls.manage_item"
    bl_label = "Manage Item"
    bl_options = {'UNDO'}

    index: IntProperty()
    action: EnumProperty(items=[
        ('REMOVE', 'Remove', ''),
        ('UP', 'Move Up', ''),
        ('DOWN', 'Move Down', ''),
        ('LOCK', 'Toggle Lock', ''),
    ])

    def execute(self, context):
        col = context.scene.global_controls
        idx = self.index

        if idx < 0 or idx >= len(col):
            return {'CANCELLED'}

        if self.action == 'REMOVE':
            col.remove(idx)
        elif self.action == 'UP' and idx > 0:
            col.move(idx, idx - 1)
        elif self.action == 'DOWN' and idx < len(col) - 1:
            col.move(idx, idx + 1)
        elif self.action == 'LOCK':
            col[idx].is_locked = not col[idx].is_locked

        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_clear_all(bpy.types.Operator):
    bl_idname = "global_controls.clear_all"
    bl_label = "Clear All"
    bl_description = "Remove all control items (confirmation required)"
    bl_options = {'UNDO'}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        context.scene.global_controls.clear()
        self.report({'INFO'}, "✓ List cleared")
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_cleanup_invalid(bpy.types.Operator):
    bl_idname = "global_controls.cleanup_invalid"
    bl_label = "Clean Up Invalid"
    bl_description = "Remove all control items whose object has been deleted"
    bl_options = {'UNDO'}

    def execute(self, context):
        col = context.scene.global_controls
        removed = 0
        for i in range(len(col) - 1, -1, -1):
            if not col[i].object:
                col.remove(i)
                removed += 1

        self.report({'INFO'}, f"✓ Cleaned up {removed} invalid item(s)")
        return {'FINISHED'}


class GLOBAL_CONTROLS_OT_edit_label(bpy.types.Operator):
    bl_idname = "global_controls.edit_label"
    bl_label = "Edit Label"
    bl_description = "Set a custom label for the control item"
    bl_options = {'UNDO'}

    index: IntProperty()
    new_label: StringProperty(name="Custom Label")

    def invoke(self, context, event):
        item = context.scene.global_controls[self.index]
        self.new_label = item.custom_label
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        context.scene.global_controls[self.index].custom_label = self.new_label
        return {'FINISHED'}


# ========================
# UI Panel
# ========================

class GLOBAL_CONTROLS_PT_main(bpy.types.Panel):
    bl_label = "Global Control Panel"
    bl_idname = "VIEW3D_PT_global_control_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Controls'

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        # === Add section ===
        box = layout.box()
        box.label(text="Add Control Item", icon='ADD')

        row = box.row(align=True)
        row.prop(scene, "gc_target_object", text="")
        row.operator("global_controls.use_active", text="", icon='EYEDROPPER')

        if scene.gc_target_object:
            row = box.row(align=True)
            row.prop(scene, "gc_prop_template", text="")
            row.menu("GLOBAL_CONTROLS_MT_presets", text="", icon='DOWNARROW_HLT')
            row.operator("global_controls.browse_properties", text="", icon='VIEWZOOM')
            row.operator("global_controls.refresh_cache", text="", icon='FILE_REFRESH')

            row = box.row(align=True)
            row.operator("global_controls.add", text="Add", icon='IMPORT')
            row.operator("global_controls.add_selected", text="Add Selected", icon='DUPLICATE')

        layout.separator()

        # === Count valid / invalid items ===
        total_count = len(scene.global_controls)
        invalid_count = sum(1 for item in scene.global_controls if not item.object)
        valid_count = total_count - invalid_count

        # === Control list header ===
        header = layout.row()
        header.label(text=f"Control List ({valid_count})", icon='OUTLINER')

        if total_count > 0:
            row = header.row(align=True)
            row.alignment = 'RIGHT'

            if invalid_count > 0:
                row.operator("global_controls.cleanup_invalid", text=f"Clean ({invalid_count})", icon='BRUSH_DATA')

            row.operator("global_controls.keyframe_all", text="", icon='KEYINGSET')
            row.operator("global_controls.delete_keyframe_all", text="", icon='KEY_DEHLT')

        if valid_count == 0:
            box = layout.box()
            col = box.column()
            col.scale_y = 0.8
            col.label(text="List is empty", icon='INFO')
            col.label(text="1. Select a target object")
            col.label(text="2. Set a property path")
            col.label(text="3. Click the Add button")
            return

        # === Draw control items ===
        current_frame = scene.frame_current

        for i, item in enumerate(scene.global_controls):
            # Skip invalid items
            if not item.object:
                continue

            main_box = layout.box()

            has_key = has_keyframe_at_frame(item.object, item.data_path, current_frame)
            key_count = get_keyframe_count(item.object, item.data_path)

            # === Header row ===
            header_row = main_box.row(align=True)

            if item.is_locked:
                status_icon = 'LOCKED'
            elif has_key:
                status_icon = 'KEYFRAME'
            else:
                status_icon = 'OBJECT_DATA'

            header_row.label(text=item.object.name, icon=status_icon)

            if key_count > 0:
                header_row.label(text=f"[{key_count}K]")

            # === Action buttons ===
            btn_row = header_row.row(align=True)
            btn_row.alignment = 'RIGHT'

            edit_op = btn_row.operator("global_controls.edit_label", text="", icon='OUTLINER_DATA_GP_LAYER')
            edit_op.index = i

            lock_icon = 'LOCKED' if item.is_locked else 'UNLOCKED'
            lock_op = btn_row.operator("global_controls.manage_item", text="", icon=lock_icon, depress=item.is_locked)
            lock_op.index = i
            lock_op.action = 'LOCK'

            up_op = btn_row.operator("global_controls.manage_item", text="", icon='TRIA_UP')
            up_op.index = i
            up_op.action = 'UP'

            down_op = btn_row.operator("global_controls.manage_item", text="", icon='TRIA_DOWN')
            down_op.index = i
            down_op.action = 'DOWN'

            del_op = btn_row.operator("global_controls.manage_item", text="", icon='X')
            del_op.index = i
            del_op.action = 'REMOVE'

            # === Property control row ===
            try:
                data_block, prop_name, index = resolve_rna_path(item.object, item.data_path)

                if data_block:
                    prop_row = main_box.row(align=True)
                    prop_row.enabled = not item.is_locked

                    label = item.custom_label if item.custom_label else item.data_path

                    # === Uniform scale feature ===
                    if item.data_path == "scale":
                        # Uniform scale toggle button
                        prop_row.prop(item, "use_uniform_scale", text="",
                                     icon='LINKED' if item.use_uniform_scale else 'UNLINKED')

                        if item.use_uniform_scale:
                            # Uniform scale mode: show a single scale slider
                            prop_row.prop(item, "uniform_scale_factor", text=label)
                        else:
                            # Normal mode: show XYZ axes
                            prop_row.prop(data_block, prop_name, text=label)
                    else:
                        # Other properties display normally
                        if index != -1:
                            prop_row.prop(data_block, prop_name, index=index, text=label)
                        else:
                            prop_row.prop(data_block, prop_name, text=label)

                    # Keyframe buttons
                    key_col = prop_row.column(align=True)
                    key_col.enabled = not item.is_locked

                    key_row = key_col.row(align=True)
                    key_icon = 'KEYFRAME_HLT' if has_key else 'KEY_HLT'
                    ins_op = key_row.operator("global_controls.insert_keyframe", text="", icon=key_icon)
                    ins_op.list_index = i

                    del_key_op = key_row.operator("global_controls.delete_keyframe", text="", icon='KEY_DEHLT')
                    del_key_op.list_index = i

                else:
                    main_box.label(text=f"⚠ Invalid path: {item.data_path}", icon='ERROR')

            except Exception as e:
                main_box.label(text=f"⚠ Error: {str(e)[:40]}", icon='ERROR')

        # === Bottom ===
        layout.separator()
        layout.operator("global_controls.clear_all", text="Clear List", icon='TRASH')


# ========================
# Registration
# ========================

classes = (
    GlobalControlItem,
    GLOBAL_CONTROLS_MT_presets,
    GLOBAL_CONTROLS_OT_set_path,
    GLOBAL_CONTROLS_OT_use_active,
    GLOBAL_CONTROLS_OT_browse_properties,
    GLOBAL_CONTROLS_OT_refresh_cache,
    GLOBAL_CONTROLS_OT_insert_keyframe,
    GLOBAL_CONTROLS_OT_delete_keyframe,
    GLOBAL_CONTROLS_OT_keyframe_all,
    GLOBAL_CONTROLS_OT_delete_keyframe_all,
    GLOBAL_CONTROLS_OT_add,
    GLOBAL_CONTROLS_OT_add_selected,
    GLOBAL_CONTROLS_OT_manage_item,
    GLOBAL_CONTROLS_OT_edit_label,
    GLOBAL_CONTROLS_OT_clear_all,
    GLOBAL_CONTROLS_OT_cleanup_invalid,
    GLOBAL_CONTROLS_PT_main,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.Scene.global_controls = CollectionProperty(type=GlobalControlItem)
    bpy.types.Scene.gc_target_object = PointerProperty(
        type=bpy.types.Object,
        name="Target Object",
        description="The object to add controls for"
    )
    bpy.types.Scene.gc_prop_template = StringProperty(
        name="Property Path",
        default="location",
        description="The data path of the property to control"
    )


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    del bpy.types.Scene.global_controls
    del bpy.types.Scene.gc_target_object
    del bpy.types.Scene.gc_prop_template


if __name__ == "__main__":
    register()
