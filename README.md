# Launch Render Kit — Blender Rendering Management

![3D render of an abstract R-shaped logo made up of blocks with some rounded corners in soft reds and oranges, text in the image reads Render Kit from the Mograph team at Launch by NTT DATA](images/RenderKit.jpg)

Collection of rendering management tools for Blender 5.2+

## Features:

- ### Render Variables

  - Adds dynamic variables to rendering output paths

    - Project variables:

      - `{{project}}` = current project name (project must be saved for this to work)

      - `{{scene}}` = active scene as defined in the UI (not rendered output)

      - `{{viewlayer}}` = active view layer as defined in the UI (not rendered output)

      - `{{collection}}` = active collection name (as selected in the outliner, also works with Batch Render feature)

      - `{{camera}}` = active camera name (works with Batch Render feature)

      - `{{item}}` = active item name (as selected in the outliner or 3D view, also works with Batch Render feature)
    
      - `{{material}}` = active material name of the active item (most useful in the context of the Render Node feature)
    
      - `{{node}}` = active node of the active material of the active item (most useful in the context of the Render Node feature)
    
      - `{{socket}}` = selected socket of the active node being rendered (only available when using Render Node from within the Material Editor)
    
      - `{{marker}}` = name of the nearest marker at or before the current frame
        - `{{marker:NEXT}}` = name of the nearest marker at or *after* the current frame
    
        - `{{marker:CAM}}` = name of the nearest marker at or before the current frame *with a camera attached*
    
        - `{{marker:string}}` = name of the nearest marker at or before the current frame *that contains the string*
    
        - Stacking all three options is allowed: `{{marker:NEXT:CAM:string}}`
    
        - To use the reserved `NEXT` or `CAM` variables as a test string, prepend an equal sign: `{{marker:=CAM}}` (will return markers with names that contain the string "CAM" regardless of camera attachment)
    
    - Image variables:
    
      - `{{display}}` = display device set in colour management
    
      - `{{space}}` = view transform applied in colour management
    
      - `{{look}}` = look applied in colour management
    
      - `{{exposure}}` = scene exposure value
    
      - `{{gamma}}` = scene gamma value
    
      - `{{curves}}` = indicates if scene curves are enabled (otherwise "off")
    
      - `{{balance}}` = returns kelvin and tint values if scene white balance is enabled (otherwise "off")
    
      - `{{compositing}}` = indicates if compositing is enabled (otherwise "off")
    
    - Render variables:
    
      - `{{engine}}` = render engine (Workbench, Eeevee, Cycles, Hydra Storm, Radeon ProRender, LuxCore)
    
      - `{{device}}` = render device (CPU, GPU)
    
      - `{{samples}}` = number of samples (includes different sets of data depending on engine)
    
      - `{{features}}` = render engine features enabled/disabled (includes different sets of data depending on engine)
    
      - `{{duration}}` = total render time in seconds (only available for final outputs)
    
      - `{{rtime}}` = total render time in HH-MM-SS format (only available for final outputs)
    
      - `{{rH}}` `{{rM}}` `{{rS}}` = total render time hour, minute, or second (for custom total render time formatting)
    
    - System variables:
    
      - `{{host}}` = computer name
    
      - `{{processor}}` = hardware info
    
      - `{{platform}}` = operating system (MacOS, Linux, Windows)
    
      - `{{system}}` = system info
    
      - `{{release}}` = Blender release info
    
      - `{{python}}` = current Python version in Blender
    
      - `{{blender}}` = current Blender version
    
    - Identifier variables:
    
      - `{{date}}` = current date in YYYY-MM-DD format
    
      - `{{y}}` `{{m}}` `{{d}}` = the current year, month, or day (for custom date formats)
    
      - `{{time}}` = current time in HH-MM-SS format
    
      - `{{H}}` `{{M}}` `{{S}}` = the current hour, minute, or second (for custom time formats)
    
      - `{{serial}}` = current render serial number (increments each time a render is started)
    
      - `{{frame}}` = current frame being rendered (same as `####`)
    
      - `{{batch}}` = batch rendering index (returns 0 if not batch rendering)
    
    - The name of the current project, scene, view layer, collection, camera, selected item, material, node, socket (for node rendering only), or closest timeline marker
    
    - The selected render engine, device, samples, features, and rendering duration (in total seconds or HH:MM:SS formats)
    
    - The current computer host, processor, platform, system type, OS version, Python version, and Blender version
    
    - Date, time, global serial number, current frame, and batch rendering index (see below batch feature)
    
      ![Screenshot-VariableList](images/Screenshot-VariableList.png)
    
    - Custom scene, render layer, and item data options are listed in a popup and a 3D view panel, with values that can be set using drivers or animation data
    
      ![Screenshot-VariableData](images/Screenshot-VariableData.png)

- ### Autosave Images

  - Automatically saves every render in a specified folder using custom name and formatting

    ![Screenshot-AutosaveImages](images/Screenshot-AutosaveImages.png)

- ### Autosave Videos

  - Automatically processes image sequences using FFmpeg after rendering completes

  - Single-frame sequences can bypass video compression and keep the still image

    ![Screenshot-AutosaveVideos](images/Screenshot-AutosaveVideos.png)

- ### Render Batch

  - One-click rendering of collections, items, cameras, or texture folders to individual images or sequences

    ![Screenshot-Batch](images/Screenshot-Batch.png)

- ### Render Node

  - One-click baking of material nodes to texture files

  - Supports non-mesh items (where mesh data is created by the item or modifiers) via temporary meshing step before rendering

    ![Screenshot-Node](images/Screenshot-Node.png)

- ### Render Screenshot

  - Save high-resolution image of selected nodes or entire node tree
    - Supports Geometry, Material, and Compositing nodes
    - Avoids local screen resolution limits by stitching multiple captures automatically

- ### Render Settings Sync

  - Copies render, output, and Render Kit settings from the current active scene to other selected scenes in the same project (much simpler than alternatives, but some of the alternatives haven't been updated for modern Blender versions)

- ### Render Proxy

  - Shortcut for triggering a proxy render with resolution and engine settings

    ![Screenshot-Proxy](images/Screenshot-Proxy.png)

- ### Render Region

  - Adds numerical inputs for the render region feature

    ![Screenshot-Region](images/Screenshot-Region.png)

- ### Render Data

  - Tracks the total time spent rendering a project and displays estimated time remaining during animation sequence rendering

- ### Render Notifications

  - Sends a push notification or announces render statistics at the completion of renders over a given time limit



## Installation via Extensions Platform:

- Go to Blender Preferences > Get Extensions > Repositories > **＋** > Add Remote Repository
- Set the URL to `https://jeinselen.github.io/Launch-Blender-Extensions/index.json`
- Enable `Check for Updates on Start`
- Filter the available extensions for "Launch" and install as needed



## Installation via Drag-and-Drop:

- Click and drag one of the file links from the [repository list page](https://jeinselen.github.io/Launch-Blender-Extensions/) into Blender



## Installation via Download:

- Download the .zip file
- Drag-and-drop the file into Blender

These latter two methods will not connect to the centralised repository here on GitHub and updates will not be automatically available. If you don't need easy updates, don't want GitHub servers to be pinged when you start up Blender, or would just like to try some extensions without adding yet another repository to your Blender settings, this is the option for you.



## Blender Version Support:

Blender 5.2.0 is the minimum version. A few features use Blender 5.3 APIs when they're available, and fall back to Blender 5.2 behaviour otherwise:

- **Compositor effects:** in Blender 5.3+, render variables are processed in File Output nodes of every compositor effect enabled for rendering. Blender 5.2 only has the single scene compositing node group.
- **Render Node colour space:** in Blender 5.3+, the sRGB and Non-Color overrides use the OCIO-independent `interop_id`, so they work with any OCIO configuration. Blender 5.2 sets the colour space by name, which requires the active OCIO configuration to include colour spaces named "sRGB" and "Non-Color".
- **Render Settings Sync:** in Blender 5.3+, the sequencer colour space is copied by `interop_id` first, then by name. Blender 5.2 copies it by name only.



## Changelog:

- ### 0.4.x
    - **Breaking:** naming convention pass. Settings and preferences now use `<feature>_<property>` names, and operators use `renderkit.<feature>_<action>`.
        - Preferences are migrated automatically (values are copied from the old names the first time the add-on loads), so no settings should need to be re-entered. FFmpeg and ImageMagick locations and Pushover keys were not renamed.
        - Operators and panels can't be migrated; custom keymaps, Quick Favorites, scripts, and panel collapse states that use the old names need to be set up again:
            - `renderkit.render_node` → `renderkit.node_render`
            - `renderkit.render_screenshot` → `renderkit.screenshot_render`
            - `renderkit.sync_scene_settings` → `renderkit.sync_settings`
            - `renderkit.variables_popup` → `renderkit.variable_popup`
            - `renderkit.values_popup` → `renderkit.variable_value_popup`
            - `renderkit.value_add` → `renderkit.variable_value_add`
            - Panels `RENDERKIT_PT_render_node` → `RENDERKIT_PT_node_render` and `RENDERKIT_PT_render_screenshot` → `RENDERKIT_PT_screenshot_render`
        - Renamed preferences (for scripts that read them): `rendernode_*` → `node_*`, `renderscreenshot_*` → `screenshot_*`, `render_variable_enable` → `variable_enable`, `enable_autosave_render` → `autosave_enable`, `show_estimated_render_time` → `display_estimated_time`, `show_total_render_time` → `display_total_time`, `minimum_time` → `notify_minimum_time`, `external_log_file` / `external_log_name` → `log_file` / `log_name`.
    - **Fixed:** Render Node removes leftover temporary objects, meshes, and images from an interrupted bake before starting.
    - **Fixed:** File Output items are restored by their socket identifier instead of list position, so adding or removing items during a render no longer restores the wrong names.
    - **Improved:** File Output storage is parsed once per render instead of every frame.
    - **Improved:** the Render Node button shows a short reason (such as "No UV Map" or "Hidden Object") when it is disabled, and baking reports progress in the status bar.
    - **Removed:** the global autosave override (add-on preference "Global Override" and its global file location, file name, serial number, and file format settings). Autosave images now always use the scene's Autosave Images settings; anyone relying on the override needs to set the autosave location, file name, and format in each project's Output Properties instead.
    - **Fixed:** Render Node reports a clear error (and the panel is disabled) when the Cycles add-on is not enabled.
    - **Fixed:** Render Proxy Animation restores all temporary settings even if rendering fails, and only changes EEVEE samples when the proxy engine is EEVEE.
    - **Fixed:** output paths left behind by an interrupted render (such as a crash) are restored before the next render starts.
    - **Fixed:** settings from the legacy `render_kit_settings` group are migrated from files saved in Blender 5.x.
    - **Fixed:** running Render Node from a script in background mode no longer crashes Blender (the completion popup is skipped when there's no window).
    - **Fixed:** Render Node restores the original selection after baking a non-mesh item (curves, text, Geometry Nodes output).
    - **Fixed:** `{{marker}}` variables return "none" in scenes without timeline markers, matching other variables with no data.
    - **Fixed:** render times just under a whole second (such as 59.999) round up correctly instead of showing "59.100".
    - **Fixed:** Autosave Videos processes animation renders of a one-frame timeline (single-frame copy or video), which were previously skipped.



## Notes:

Software is provided as-is with no warranty or provision of suitability. These are internal tools and are shared because we want to support an open community. Bug reports are welcomed, but we cannot commit to fixing or adding features. Not all features may be actively maintained, as they're updated on an as-needed basis.
