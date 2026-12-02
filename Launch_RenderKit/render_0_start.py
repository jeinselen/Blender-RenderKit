# General features
import bpy
from bpy.app.handlers import persistent
import time
import json

# Local imports
from .render_variables import replace_variables
from . import utility_data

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

def _renderkit_start(scene):
	prefs = bpy.context.preferences.addons[__package__].preferences
	# Cache preferences for the per-frame handlers so they avoid bpy.context access mid-render
	utility_data.cache_prefs(prefs)
	settings = scene.renderkit_settings
	
	compositing = scene.compositing_node_group
	
	# Initial render data
#	settings.start_time = str(time.time())
#	settings.start_frame = -1
#	settings.sequence_active = False
#	settings.serial_used = False
	utility_data.render_set_start(time.time())
	
	# Reset FFmpeg paths
	settings.autosave_video_render_path = ""
	settings.autosave_video_prores_path = ""
	settings.autosave_video_mp4_path = ""
	settings.autosave_video_custom_path = ""
	settings.autosave_video_still_path = ""
	
	# If variable processing is turned on
	if prefs.render_variable_enable:
		# Save original output file path
		settings.output_file_path = filepath = scene.render.filepath
		
		# Check for serial number usage
		if '{serial}' in scene.render.filepath:
#			settings.serial_used = True
			utility_data.render_set_serial(True)
	
	# Save compositing node file paths if turned on in the plugin settings and compositing is enabled
	if prefs.render_variable_enable and scene.render.use_compositing and compositing:
		# Iterate through Compositor nodes, adding all file output node path and sub-path variables to a dictionary
		node_settings = {}
		for node in compositing.nodes:
			
			# Check if the node is a File Output node and unmuted
			if isinstance(node, bpy.types.CompositorNodeOutputFile) and not node.mute:
				# Save original values for each File Output node.
				node_settings[node.name] = {
					"directory": node.directory,
					"file_name": node.file_name,
					"outputs": {}
				}
				
				# Check for serial number usage
				if '{serial}' in node.directory or '{serial}' in node.file_name:
					utility_data.render_set_serial(True)
				
				# Save the original name of each output item.
				for i, output_port in enumerate(node.file_output_items):
					node_settings[node.name]["outputs"][i] = {"name": output_port.name}
					if '{serial}' in output_port.name:
							utility_data.render_set_serial(True)
		
		# Convert the dictionary to JSON format and save to the plugin preferences for safekeeping while rendering
		settings.output_file_nodes = json.dumps(node_settings)
	
	
	
	# If file name processing is enabled and a sequence is underway, re-process output variables
	# Note: {serial} usage is not checked here as it should have already been completed by the renderkit_start function
	if prefs.render_variable_enable:
		
		# Filter render output file path
		if settings.output_file_path:
			# Replace scene filepath output with the processed version from the original saved version
			scene.render.filepath = replace_variables(scene, settings.output_file_path)
			
		# Filter compositing node file paths
		if scene.render.use_compositing and compositing and settings.output_file_nodes:
			# Get the JSON data from the preferences string where it was stashed
			json_data = settings.output_file_nodes
			
			# If the JSON data is not empty, deserialize it and update the string values with new variables
			if json_data:
				node_settings = json.loads(json_data)
				
				# Get node data
				for node_name, node_data in node_settings.items():
					node = compositing.nodes.get(node_name)
					
					# Check if the node is a File Output node and unmuted
					if isinstance(node, bpy.types.CompositorNodeOutputFile) and not node.mute:
						node.directory = replace_variables(scene, node_data.get("directory", node.directory))
						node.file_name = replace_variables(scene, node_data.get("file_name", node.file_name))
						
						# Get output port data
						output_port_data = node_data.get("outputs", {})
						for i, port_data in output_port_data.items():
								output_port = node.file_output_items[int(i)]
								output_port.name = replace_variables(scene, port_data.get("name", output_port.name))
