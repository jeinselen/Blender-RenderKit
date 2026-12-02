import bpy
from bpy.app.handlers import persistent

###########################################################################
# Migration functions for settings from earlier versions
# •Move per-scene settings from the legacy "render_kit_settings" property group (versions before 0.4.0) into "renderkit_settings"
# •Runs shortly after registration (bpy.data may be restricted during register) and again after every file load
#
# Raw stored values carry over directly because property identifiers and enum item order are unchanged
# Add-on preferences cannot be migrated from Python, so renamed preferences revert to their defaults

def migrate_scene_settings():
	for scene in bpy.data.scenes:
		legacy = scene.get("render_kit_settings")
		if legacy is None:
			continue
		try:
			legacy = legacy.to_dict()
			settings = scene.renderkit_settings
			known = settings.bl_rna.properties.keys()
			for key, value in legacy.items():
				if key in known:
					try:
						settings[key] = value
					except Exception:
						pass
			del scene["render_kit_settings"]
		except Exception as exc:
			print(str(exc) + " | Error in Render Kit: failed to migrate legacy scene settings for " + scene.name)
	return None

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
