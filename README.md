# Global Control Panel

A Blender extension that lets you build a custom control panel for **any animatable property of any object** — including custom (ID) properties — with full keyframe support.

> Compatible with Blender 4.2+ including 5.0 (Blender Extensions platform).
> Tested on Blender 4.2, 4.5 LTS, and 5.0.

## Features

- **Custom Control Panel** — Collect any animatable property of any object (location / rotation / scale / visibility / color / modifier parameters / material properties, etc.) into a single sidebar panel.
- **Custom Property Support** — Control custom (ID) properties using the `["property_name"]` bracket syntax. Custom properties are automatically discovered and listed when browsing, and can be keyframed just like built-in properties.
- **Smart Property Discovery** — Browse and select controllable properties via a search popup; data paths are generated automatically. Traverses up to 3 levels deep into collections (modifiers, constraints, etc.).
- **Preset Menu** — One-click shortcuts for commonly used properties:
  - Transform (Location / Rotation / Scale, individual axes or combined)
  - Visibility (Viewport / Render)
  - Appearance (Object Color / Empty Display Size)
  - Common Modifiers (Subdivision / Solidify / Array)
  - Material (Diffuse Color / Roughness / Metallic)
- **Full Keyframe Support**:
  - Insert / delete keyframes for individual items at the current frame.
  - Batch insert / delete keyframes at the current frame for all unlocked items.
  - Each list item shows real-time keyframe status (icon) and keyframe count `[nK]`.
- **Uniform Scale** — Toggle between uniform and free scaling for the `scale` property; a single slider drives XYZ.
- **Management Tools** — Custom labels, color tags, lock, move up/down, delete, batch-add selected objects, and clean up invalid items (controls whose object has been deleted).

## Installation

### Option 1: From the Extensions Platform (after publishing)
1. Open Blender → Edit › Preferences › Get Extensions;
2. Search for `Global Control Panel` and install.

### Option 2: Install from Disk (development / testing)
1. Download the extension package `global_control_panel-1.1.1.zip`;
2. Blender → Edit › Preferences › Get Extensions › Install from Disk;
3. Enable the extension.

### Option 3: Command-line Build (for developers)
Run inside the extension directory (where `blender_manifest.toml` is located):

```bash
blender --command extension build
blender --command extension validate
```

The generated `<id>-<version>.zip` is the publishable package that can be
uploaded to https://extensions.blender.org/.

## Usage

1. In the 3D Viewport sidebar (N-panel), switch to the **Controls** tab.
2. Select a target object (or click the eyedropper to use the active object).
3. Set the property path: type it manually, pick a preset from the dropdown, or click the magnifier to browse.
4. Click **Add** to add it to the control list (or **Add Selected** to add the same property for multiple objects at once).
5. Drag the value slider directly in the list item; click the keyframe buttons to insert / delete keyframes at the current frame.

### Using Custom Properties

Custom (ID) properties are automatically discovered when you browse properties. You can also type them manually:

- `["my_property"]` — a single custom property on the object
- `["my_property"][0]` — the first element of a custom array property

Custom properties support keyframing and all management features (labels, color tags, lock, etc.) just like built-in properties.

## Permissions

This extension only manipulates internal Blender data. It does not access the file system, network, clipboard, camera, or microphone, so no additional permissions are declared.

## License

GPL-3.0-or-later. See `LICENSE` for details.
