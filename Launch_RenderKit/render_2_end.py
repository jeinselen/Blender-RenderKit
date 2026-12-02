# General features
import bpy
from bpy.app.handlers import persistent
import time

# Local imports
from .utility_image import save_image
from .utility_log import save_log
from .utility_notifications import render_notifications
from . import utility_data
from .utility_nodes import restore_file_output_nodes

###########################################################################
# Post-render function
# •Reset render status variables
# •Reset output paths with original keywords
# •Autosave final rendered image
# •Send render complete alerts
# •Save log file

@persistent
def renderkit_end(scene):
	# Isolate handler faults from the render loop
	try:
		_renderkit_end(scene)
	except Exception:
		import traceback
		print("[RenderKit] error in render_complete/render_cancel handler:")
		traceback.print_exc()

def _renderkit_end(scene):
	# Use preferences cached at render_init to avoid bpy.context access mid-render
	prefs = utility_data.get_prefs()
	if prefs is None:
		prefs = bpy.context.preferences.addons[__package__].preferences
	settings = scene.renderkit_settings
	
	# Sequence tracking and start frame are reset by render_set_end at the very end of this function
	
	# FFmpeg processing is handled in the renderkit_frame_post function (render_1_frame.py) in order to properly support timeline segmentation
	
	# Calculate elapsed render time and update total
	render_time = round(time.time() - utility_data.render_get_start_time(), 2)
	settings.total_render_time += render_time
	
	# If render variables are enabled, reset all output paths after rendering completes
	if prefs.variable_enable:
		
		# Restore unprocessed file path if processing is enabled
		if settings.output_file_path:
			scene.render.filepath = settings.output_file_path
			# Clear output file path storage
			settings.output_file_path = ""
		
		# Restore unprocessed File Output node paths
		if settings.output_file_nodes:
			restore_file_output_nodes(utility_data.get_file_output_nodes(settings.output_file_nodes))
			
			# Clear output node storage
			settings.output_file_nodes = ""
	
	# Features that require the project to be saved
	if bpy.data.filepath:
		# Save external log file
		if prefs.log_file:
			save_log(render_time)
		
		# Autosave rendered image
		if prefs.autosave_enable:
			save_image(scene=scene, render_time=render_time)
	
	# Render complete notifications
	if prefs.pushover_enable or prefs.voice_enable:
		render_notifications(scene, render_time)
	
	# Increment the output serial number if it was used in any output path
	# This must be done after all other steps are completed
	if utility_data.render_get_serial():
		settings.output_file_serial += 1
		utility_data.render_set_serial(False)
	
	# Reset all render state values
	utility_data.render_set_end()
	
	return {'FINISHED'}
