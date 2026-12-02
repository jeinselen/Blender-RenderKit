# General features
import bpy
from bpy.app.handlers import persistent
import os
import time

# Local imports
from .render_variables import replace_variables
from .utility_ffmpeg import process_ffmpeg
from . import utility_data
from .utility_nodes import apply_file_output_variables

###########################################################################
# During render functions
# •Output location variables update
# •Remaining render time estimation

@persistent
def renderkit_frame_pre(scene):
	# Isolate handler faults from the render loop
	try:
		_renderkit_frame_pre(scene)
	except Exception:
		import traceback
		print("[RenderKit] error in render_pre handler:")
		traceback.print_exc()

def _renderkit_frame_pre(scene):
	settings = scene.renderkit_settings
	
	# If video sequence is inactive and our current frame is not our starting frame, assume we're rendering a sequence
	utility_data.render_set_sequence(scene.frame_current)
	
	# Save starting frame (this should only happen once during a sequence)
	utility_data.render_set_start_frame(scene.frame_current)
	
	# If file name processing is enabled and a sequence is underway, re-process output variables
	# Note: {serial} usage is not checked here as it should have already been completed by the renderkit_start function
	# Use preferences cached at render_init to avoid per-frame bpy.context access
	prefs = utility_data.get_prefs()
	if prefs is None:
		prefs = bpy.context.preferences.addons[__package__].preferences
	if prefs.variable_enable:
		resolve_output_variables(scene, settings)

def resolve_output_variables(scene, settings):
	"""Replace variables in the render output path and File Output nodes, starting from the stored originals."""
	# Filter render output file path
	if settings.output_file_path:
		# Write only when the resolved value changes to avoid redundant per-frame RNA writes
		new_filepath = replace_variables(scene, settings.output_file_path)
		if scene.render.filepath != new_filepath:
			scene.render.filepath = new_filepath
	
	# Filter compositing node file paths
	if scene.render.use_compositing and settings.output_file_nodes:
		apply_file_output_variables(utility_data.get_file_output_nodes(settings.output_file_nodes), lambda value: replace_variables(scene, value))



@persistent
def renderkit_frame_post(scene):
	# Isolate handler faults from the render loop
	try:
		_renderkit_frame_post(scene)
	except Exception:
		import traceback
		print("[RenderKit] error in render_post handler:")
		traceback.print_exc()

def _renderkit_frame_post(scene):
	settings = scene.renderkit_settings
	
	# Save the path and frame position before trackers are updated below
	# Used both for segment-boundary detection and for the final frame
	prev_path = settings.autosave_video_render_path
	curr_path = scene.render.filepath
	segment_changed = bool(prev_path) and prev_path != curr_path
	last_frame = scene.frame_current == scene.frame_end
	
	# If processing is enabled and command path exists
	# Use preferences cached at render_init to avoid per-frame bpy.context access
	prefs = utility_data.get_prefs()
	if prefs is None:
		prefs = bpy.context.preferences.addons[__package__].preferences
	
	# Determine if outputs should be compiled this frame
	process_outputs = (
		prefs.ffmpeg_processing and prefs.ffmpeg_exists
		and (settings.autosave_video_prores or settings.autosave_video_mp4
			or settings.autosave_video_custom or settings.autosave_video_still))
	
	# Track usage of output serial in Autosave Video outputs
	def track_serial():
		if settings.autosave_video_prores and '{serial}' in settings.autosave_video_prores_location:
			utility_data.render_set_serial(True)
		if settings.autosave_video_mp4 and '{serial}' in settings.autosave_video_mp4_location:
			utility_data.render_set_serial(True)
		if settings.autosave_video_custom and '{serial}' in settings.autosave_video_custom_location:
			utility_data.render_set_serial(True)
		if settings.autosave_video_still and '{serial}' in settings.autosave_video_still_location:
			utility_data.render_set_serial(True)
	
	# If sequence rendering is currently active
	if utility_data.render_get_sequence():
		# If it's not the last frame, estimate time remaining
		if scene.frame_current < scene.frame_end:
			# Elapsed time (Current - Render Start)
			render_time = time.time() - utility_data.render_get_start_time()
			# Divide by number of frames completed
			render_time /= scene.frame_current - utility_data.render_get_start_frame() + 1
			# Multiply by number of frames assumed unrendered (does not account for previously completed frames beyond the current frame)
			render_time *= scene.frame_end - scene.frame_current
			# Store estimated render time remaining
			utility_data.render_set_estimate(render_time)
		
		# When the output path changes mid-sequence, previous segment (or end of timeline) has completed rendering and can be processed
		if process_outputs and (segment_changed or last_frame):
			process_ffmpeg(scene, render_path=prev_path)
			track_serial()
	
	# Store processed render path for checking against during a video sequence, and to give the final frame fix below the current frame's output paths
	settings.autosave_video_render_path = curr_path
	settings.autosave_video_prores_path = replace_variables(scene, settings.autosave_video_prores_location)
	settings.autosave_video_mp4_path = replace_variables(scene, settings.autosave_video_mp4_location)
	settings.autosave_video_custom_path = replace_variables(scene, settings.autosave_video_custom_location)
	settings.autosave_video_still_path = replace_variables(scene, settings.autosave_video_still_location)
	
	# Final frame fix: when the last frame starts a brand-new segment, only the PREVIOUS segment has been compiled, leaving the final frame unpressed
	if utility_data.render_get_sequence() and process_outputs and segment_changed and last_frame:
		process_ffmpeg(scene, render_path=curr_path)
		track_serial()
	
	# A one-frame timeline never becomes an active sequence, and Blender doesn't say whether a render is an animation,
	# so treat it as a sequence when this render saved the frame image (batch stills also save images and are skipped)
	if process_outputs and not utility_data.render_get_sequence() and scene.frame_start == scene.frame_end and not (settings.batch_active and settings.batch_range == 'IMAGE'):
		frame_path = bpy.path.abspath(scene.render.frame_path(frame=scene.frame_current))
		# One second of tolerance for file systems with coarse modification times
		if os.path.isfile(frame_path) and os.path.getmtime(frame_path) >= utility_data.render_get_start_time() - 1.0:
			process_ffmpeg(scene, render_path=curr_path)
			track_serial()
