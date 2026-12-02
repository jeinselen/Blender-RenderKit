import bpy
from bpy.app.handlers import persistent

###########################################################################
# Migration functions for settings from earlier versions
# •Move per-scene settings from the legacy "render_kit_settings" property group (versions before 0.4.0) into "renderkit_settings"
# •Runs shortly after registration (bpy.data may be restricted during register) and again after every file load
#
# Raw stored values carry over directly because property identifiers and enum item order are unchanged
# •Renamed add-on preferences (0.4.x naming pass) are copied from their old names in migrate_preferences()

LEGACY_NAME = "render_kit_settings"
SETTINGS_NAME = "renderkit_settings"

# Convert an ID property value into plain Python data that can be assigned back
def _plain(value):
	if hasattr(value, "keys") and hasattr(value, "items"):
		return {key: _plain(item) for key, item in value.items()}
	if hasattr(value, "to_list"):
		return value.to_list()
	if isinstance(value, (str, bytes)):
		return value
	try:
		return [_plain(item) for item in value]
	except TypeError:
		return value

def migrate_scene_settings():
	for scene in bpy.data.scenes:
		# Linked (library) scenes can't be written to
		if scene.library is not None:
			continue
		try:
			# Blender 5.0+ stores properties registered through bpy.props in a separate "system" group,
			# while earlier files (and plain custom properties) use the datablock itself
			# Lookups never create the system group (that would mark the scene as changed)
			system = scene.bl_system_properties_get(do_create=False)
			sources = [storage for storage in (scene, system) if storage is not None and LEGACY_NAME in storage.keys()]
			if not sources:
				continue
			
			known = scene.renderkit_settings.bl_rna.properties.keys()
			
			# Merge values from every location, with the system group taking priority (listed last)
			legacy = {}
			for storage in sources:
				for key, value in _plain(storage[LEGACY_NAME]).items():
					if key in known:
						legacy[key] = value
			
			# Only the presence of a key means it was set in the new group. Its value
			# may intentionally be zero, False, or an empty string/list.
			system = scene.bl_system_properties_get(do_create=True)
			current = _plain(system[SETTINGS_NAME]) if SETTINGS_NAME in system.keys() else {}
			merged = {**legacy, **current}
			
			# Group values can't be assigned over an existing group
			if SETTINGS_NAME in system.keys():
				del system[SETTINGS_NAME]
			system[SETTINGS_NAME] = merged
			
			# Remove the legacy values from both locations
			for storage in sources:
				del storage[LEGACY_NAME]
		except Exception as exc:
			print(str(exc) + " | Error in Render Kit: failed to migrate legacy scene settings for " + scene.name)
	return None

###########################################################################
# Preference migration
# •Renamed add-on preferences keep their old values in the preferences file under the old key
# •Blender 5.x exposes unregistered values through the "system" properties of the preferences entry
# •Old values are copied to the new name (unless the new name was already set) and then removed

PREFERENCE_RENAMES = {
	"rendernode_enable": "node_enable",
	"rendernode_category": "node_category",
	"renderscreenshot_enable": "screenshot_enable",
	"renderscreenshot_category": "screenshot_category",
	"render_variable_enable": "variable_enable",
	"enable_autosave_render": "autosave_enable",
	"show_estimated_render_time": "display_estimated_time",
	"show_total_render_time": "display_total_time",
	"minimum_time": "notify_minimum_time",
	"external_log_file": "log_file",
	"external_log_name": "log_name",
}

def migrate_preferences(prefs):
	"""Copy renamed preference values to their new names. Returns the list of new names that were set."""
	migrated = []
	try:
		system = prefs.bl_system_properties_get(do_create=False)
		if system is None:
			return migrated
		for old_name, new_name in PREFERENCE_RENAMES.items():
			stored = system.keys()
			if old_name not in stored:
				continue
			# Values explicitly set under the new name always win
			if new_name not in stored:
				setattr(prefs, new_name, system[old_name])
				migrated.append(new_name)
			del system[old_name]
	except Exception as exc:
		print(str(exc) + " | Error in Render Kit: failed to migrate renamed preferences")
	return migrated

@persistent
def migrate_load_post(filepath):
	migrate_scene_settings()



###########################################################################
# Registration

def register():
	bpy.app.timers.register(migrate_scene_settings, first_interval=0.2)
	bpy.app.handlers.load_post.append(migrate_load_post)

def unregister():
	if migrate_load_post in bpy.app.handlers.load_post:
		bpy.app.handlers.load_post.remove(migrate_load_post)
	if bpy.app.timers.is_registered(migrate_scene_settings):
		bpy.app.timers.unregister(migrate_scene_settings)
