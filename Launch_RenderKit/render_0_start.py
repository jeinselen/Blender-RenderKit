# General features
import bpy
from bpy.app.handlers import persistent
import time
import json

# Local imports
from . import utility_data
from .render_1_frame import resolve_output_variables
from .utility_nodes import store_file_output_nodes, restore_file_output_nodes

###########################################################################
# Pre-render function
# •Set render status variables
# •Save start time for calculations
# •Replace output variables

@persistent
def renderkit_start(scene):
	# Isolate handler faults from the render loop
	try:
		_renderkit_start(scene)
	except Exception:
		import traceback
		print("[RenderKit] error in render_init handler:")
		traceback.print_exc()

def restore_stale_output_storage(scene, settings):
	"""Restore original output paths left behind by a render that never reached render_complete/render_cancel (for example, Blender crashed and the file was recovered)."""
	# Without this, the already-resolved paths would be captured as the "originals" for the new render
	if settings.output_file_path:
		scene.render.filepath = settings.output_file_path
		settings.output_file_path = ""
	
	if settings.output_file_nodes:
		try:
			restore_file_output_nodes(json.loads(settings.output_file_nodes))
		except Exception as exc:
			print(f"Render Kit — failed to restore stale File Output nodes: {exc}")
		settings.output_file_nodes = ""

def _renderkit_start(scene):
	prefs = bpy.context.preferences.addons[__package__].preferences
	# Cache preferences for the per-frame handlers so they avoid bpy.context access mid-render
	utility_data.cache_prefs(prefs)
	settings = scene.renderkit_settings
	
	# Initial render data
	utility_data.render_set_start(time.time())
	
	# Restore leftover original values from an interrupted render before capturing new ones
	restore_stale_output_storage(scene, settings)
	
	# Reset FFmpeg paths
	settings.autosave_video_render_path = ""
	settings.autosave_video_prores_path = ""
	settings.autosave_video_mp4_path = ""
	settings.autosave_video_custom_path = ""
	settings.autosave_video_still_path = ""
	
	# If variable processing is turned on
	if prefs.variable_enable:
		# Save original output file path
		settings.output_file_path = scene.render.filepath
		
		# Check for serial number usage
		if '{serial}' in scene.render.filepath:
			utility_data.render_set_serial(True)
	
	# Save compositing node file paths if turned on in the plugin settings and compositing is enabled
	if prefs.variable_enable and scene.render.use_compositing:
		# Store the original values of every File Output node (one entry per compositing node group)
		node_settings, serial_used = store_file_output_nodes(scene)
		if serial_used:
			utility_data.render_set_serial(True)
		
		# Convert the dictionary to JSON format and save to the plugin preferences for safekeeping while rendering
		settings.output_file_nodes = json.dumps(node_settings)
		
		# Cache the parsed storage so the per-frame handler doesn't have to re-parse the JSON (cleared in render_set_end)
		utility_data.cache_file_output_nodes(node_settings)
	
	# Blender reads the movie file path, the still image path, and the first frame's File Output paths before render_pre runs,
	# so the first frame has to be resolved here as well as in renderkit_frame_pre
	if prefs.variable_enable:
		resolve_output_variables(scene, settings)
