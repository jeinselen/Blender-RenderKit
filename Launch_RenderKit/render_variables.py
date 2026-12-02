# General features
import bpy
import datetime

# File paths
import os

# Variable data
import platform
from re import sub, compile

# Internal imports
from .utility_time import seconds_to_strings
from . import utility_panel

# Replace characters that are unsafe in file paths, Windows is the most limited (< > : " / \ | ? *)
def sanitise_name(name):
	return sub(r'[<>:"/\\\|?*]+', "-", name)

# Matches {marker} and {marker:...} tokens after unescaping (single braces)
# Group 1 is the raw spec after the first colon (or None for a bare {marker})
MARKER_TOKEN = compile(r'\{marker(?::([^}]*))?\}')

# Available variables
# Includes both headers (string starting with "title,") and variables (string with brackets, commas segment multi-variable lines)
VARIABLE_ARRAY = ["title,Project,SCENE_DATA",
					"{{project}}", "{{scene}}", "{{viewlayer}}", "{{collection}}", "{{camera}}", "{{item}}", "{{material}}", "{{node}}", "{{socket}}", "{{marker}}",
				"title,Image,NODE_COMPOSITING",
					"{{display}}", "{{space}}", "{{look}}", "{{exposure}}", "{{gamma}}", "{{curves}}", "{{balance}}", "{{compositing}}",
				"title,Render,SCENE",
					"{{engine}}", "{{device}}", "{{samples}}", "{{features}}", "{{duration}}", "{{rtime}}", "{{rH}},{{rM}},{{rS}}",
				"title,System,DESKTOP",
					"{{host}}", "{{processor}}", "{{platform}}", "{{system}}", "{{release}}", "{{python}}", "{{blender}}",
				"title,Identifier,COPY_ID",
					"{{date}}", "{{y}},{{m}},{{d}}", "{{time}}", "{{H}},{{M}},{{S}}", "{{serial}}", "{{frame}}", "{{batch}}",
				]

# Available values
# Includes both headers (string starting with "title,") and value properties (string with brackets)
VALUE_ARRAY =   ["title,Scene,SCENE_DATA",
					"{{s0}}", "{{s1}}", "{{s2}}", "{{s3}}", "{{s4}}", "{{s5}}", "{{s6}}", "{{s7}}", "{{s8}}", "{{s9}}",
				"title,View Layer,RENDERLAYERS",
					"{{v0}}", "{{v1}}", "{{v2}}", "{{v3}}", "{{v4}}", "{{v5}}", "{{v6}}", "{{v7}}", "{{v8}}", "{{v9}}",
				"title,Active Item,OBJECT_DATA",
					"{{i0}}", "{{i1}}", "{{i2}}", "{{i3}}", "{{i4}}", "{{i5}}", "{{i6}}", "{{i7}}", "{{i8}}", "{{i9}}",
#				"title,Active Material,MATERIAL",
#					"{{m0}}", "{{m1}}", "{{m2}}", "{{m3}}", "{{m4}}", "{{m5}}", "{{m6}}", "{{m7}}", "{{m8}}", "{{m9}}",
				]

VALUE_NAME = "RenderKit_Value_"



###########################################################################
# Marker variable resolver
# 	•spec is the raw text after the first colon, or None for a bare {marker} variable
# 	•NEXT and CAM are reserved case-sensitive keywords (look ahead / require camera)
# 	•any other token filters results with first occurrence stripped from the returned marker name
# 	•prefix a filter with = to use it as a filter even when it collides with a keyword {marker:=CAM}
# 	•keywords/filter can be stacked in any order; if multiple filters are given, the last one wins
# Data reads only (marker.frame/.camera/.name) — no operators or context access

def resolve_marker(scene, scene_frame, spec):
	marker_next = False
	marker_cam = False
	marker_contains = ''
	if spec:
		for token in spec.split(':'):
			if token.startswith('='): # Force string filter (=CAM matches marker names containing "CAM")
				marker_contains = token[1:]
			elif token == 'NEXT':
				marker_next = True
			elif token == 'CAM':
				marker_cam = True
			elif token: # Non-empty, non-keyword token is a substring filter
				marker_contains = token
	
	nearest_name = 'none'
	nearest_frame = 1000000000 if marker_next else -1000000000
	for marker in scene.timeline_markers:
		if marker_next:
			if marker.frame < scene_frame or marker.frame >= nearest_frame:
				continue
		else:
			if marker.frame > scene_frame or marker.frame <= nearest_frame:
				continue
		if marker_cam and not marker.camera:
			continue
		if marker_contains and marker_contains not in marker.name:
			continue
		nearest_frame = marker.frame
		nearest_name = marker.name
	
	# Strip the filter string from the resulting marker name (only first occurrence in name)
	if marker_contains and nearest_name != 'none':
		nearest_name = nearest_name.replace(marker_contains, '', 1)
	return sanitise_name(nearest_name)



# Variable replacement function
# •Prepopulate data that requires more logic
# •Replace all variables
# 	•Replaces {duration}{rtime}{rH}{rM}{rS} only if valid 0.0+ float is provided
# 	•Replaces {serial} only if valid 0+ integer is provided

def replace_variables(scene, string, render_time=-1.0, serial=-1, socket=''):
	# Resolve the render engine without depending on bpy.context to help prevent potential access errors
	render_engine = scene.render.engine
	
	# Fall back to the scene's first view layer if context view layer isn't accessible via bpy.context
	try:
		view_layer = bpy.context.view_layer
	except (AttributeError, RuntimeError):
		view_layer = None
	if view_layer is None or view_layer.id_data is not scene:
		view_layer = scene.view_layers[0] if len(scene.view_layers) else None
	
	settings = scene.renderkit_settings
	
	# Get render engine feature sets
	if render_engine == 'BLENDER_WORKBENCH':
		engine_name = 'Workbench'
		render_device = 'GPU'
		render_samples = scene.display.render_aa
		render_features = scene.display.shading.light.title().replace("Matcap", "MatCap") + '+' + scene.display.shading.color_type.title()
	
	elif render_engine == 'HYDRA_STORM':
		engine_name = 'HydraStorm'
		render_device = 'GPU'
		render_samples = str(scene.hydra_storm.final.max_lights)
		render_features = str(scene.hydra_storm.final.volume_raymarching_step_size) + '+' + str(scene.hydra_storm.final.volume_raymarching_step_size_lighting) + '+' + str(scene.hydra_storm.final.volume_max_texture_memory_per_field)
	
	elif render_engine in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
		engine_name = 'Eevee'
		render_device = 'GPU'
		
		# General features
		render_samples = str(scene.eevee.taa_render_samples)
		if getattr(scene.eevee, 'time_limit', 0) > 0:
			render_samples += '+' + str("%.2f" % scene.eevee.time_limit) + 's'
		if scene.eevee.use_shadows:
			render_samples += '+Shadows'
			render_samples += '+' + str(scene.eevee.shadow_ray_count)
			render_samples += '+' + str(scene.eevee.shadow_step_count)
			if scene.eevee.use_volumetric_shadows:
				render_samples += '+VolumeShadows'
				render_samples += '+' + str(scene.eevee.volumetric_shadow_samples)
				render_samples += '+' + str(scene.eevee.shadow_resolution_scale)
		render_samples += '+Volumes+' + str(scene.eevee.volumetric_tile_size)
		render_samples += '+' + str(scene.eevee.volumetric_samples)
		render_samples += '+' + str("%.2f" % scene.eevee.volumetric_sample_distribution)
		render_samples += '+' + str(scene.eevee.volumetric_ray_depth)
		render_samples += '+DOF+' + str("%.2f" % scene.eevee.bokeh_max_size) + 'px'
		render_samples += '+' + str("%.2f" % scene.eevee.bokeh_threshold)
		render_samples += '+' + str("%.2f" % scene.eevee.bokeh_neighbor_max)
		if scene.eevee.use_bokeh_jittered:
			render_samples += '+JC+' + str("%.2f" % scene.eevee.bokeh_overblur)
		if scene.render.use_motion_blur:
			render_samples += '+MB+' + scene.render.motion_blur_position
			render_samples += '+' + str("%.2f" % scene.render.motion_blur_shutter)
			render_samples += '+' + str("%.2f" % scene.eevee.motion_blur_depth_scale)
			render_samples += '+' + str(scene.eevee.motion_blur_max) + 'px'
			render_samples += '+' + str(scene.eevee.motion_blur_steps)
		if scene.render.use_simplify:
			render_samples += '+Simplify'
		if scene.render.use_high_quality_normals:
			render_samples += '+HQN'
		
		# Raytracing specific features
		if scene.eevee.use_raytracing:
			render_features = 'RT'
			render_features += '+' + str(scene.eevee.ray_tracing_method)
			render_features += '+' + str(scene.eevee.ray_tracing_options.resolution_scale)
			render_features += '+' + str("%.2f" % scene.eevee.ray_tracing_options.screen_trace_quality)
			render_features += '+' + str("%.2f" % scene.eevee.ray_tracing_options.screen_trace_thickness) + 'm'
			if scene.eevee.ray_tracing_options.use_denoise:
				render_features += '+DN'
				render_features += '+DS' if scene.eevee.ray_tracing_options.denoise_spatial else ''
				render_features += '+DT' if scene.eevee.ray_tracing_options.denoise_temporal else ''
				render_features += '+DB' if scene.eevee.ray_tracing_options.denoise_bilateral else ''
			if scene.eevee.use_fast_gi:
				render_features += '+FastGI'
				render_features += '+' + str("%.2f" % scene.eevee.ray_tracing_options.trace_max_roughness)
				render_features += '+' + str(scene.eevee.fast_gi_method)
				render_features += '+' + str(scene.eevee.fast_gi_resolution)
				render_features += '+' + str(scene.eevee.fast_gi_ray_count)
				render_features += '+' + str(scene.eevee.fast_gi_step_count)
				render_features += '+' + str("%.2f" % scene.eevee.fast_gi_quality)
				render_features += '+' + str("%.2f" % scene.eevee.fast_gi_distance) + 'm'
				render_features += '+' + str("%.2f" % scene.eevee.fast_gi_thickness_near) + 'm'
				render_features += '+' + str("%.2f" % scene.eevee.fast_gi_bias)
		else:
			render_features = 'NoRT'
	
	elif render_engine == 'CYCLES':
		engine_name = 'Cycles'
		render_device = scene.cycles.device
		# Add compute device type if GPU is enabled
		# if render_device == "GPU":
			# render_device += '_' + bpy.context.preferences.addons["cycles"].preferences.compute_device_type
		render_samples = str(round(scene.cycles.adaptive_threshold, 4)) + '+' + str(scene.cycles.samples) + '+' + str(scene.cycles.adaptive_min_samples)
		render_features = str(scene.cycles.max_bounces) + '+' + str(scene.cycles.diffuse_bounces) + '+' + str(scene.cycles.glossy_bounces) + '+' + str(scene.cycles.transmission_bounces) + '+' + str(scene.cycles.volume_bounces) + '+' + str(scene.cycles.transparent_max_bounces)
	
	elif render_engine == 'RPR':
		engine_name = 'ProRender'
		# Compile array of enabled devices
		render_devices_array = []
		if bpy.context.preferences.addons["rprblender"].preferences.settings.final_devices.cpu_state:
			render_devices_array.append('CPU')
		for gpu in bpy.context.preferences.addons["rprblender"].preferences.settings.final_devices.available_gpu_states:
			if gpu:
				render_devices_array.append('GPU')
		render_device = 'none' if len(render_devices_array) == 0 else '+'.join(render_devices_array)
		render_samples = str(scene.rpr.limits.min_samples) + '+' + str(scene.rpr.limits.max_samples) + '+' + str(round(scene.rpr.limits.noise_threshold, 4))
		render_features = str(scene.rpr.max_ray_depth) + '+' + str(scene.rpr.diffuse_depth) + '+' + str(scene.rpr.glossy_depth) + '+' + str(scene.rpr.refraction_depth) + '+' + str(scene.rpr.glossy_refraction_depth) + '+' + str(scene.rpr.shadow_depth)
	
	elif render_engine == 'LUXCORE':
		engine_name = 'LuxCore'
		render_device = 'CPU' if scene.luxcore.config.device == 'CPU' else 'GPU'
		# Samples returns the halt conditions for time, samples, and/or noise threshold
		render_samples = ''
		if scene.luxcore.halt.use_time:
			render_samples += str(scene.luxcore.halt.time) + 's'
		if scene.luxcore.halt.use_samples:
			if len(render_samples) > 0:
				render_samples += '+'
			render_samples += str(scene.luxcore.halt.samples)
		if scene.luxcore.halt.use_noise_thresh:
			if len(render_samples) > 0:
				render_samples += '+'
			render_samples += str(scene.luxcore.halt.noise_thresh) + '+' + str(scene.luxcore.halt.noise_thresh_warmup) + '+' + str(scene.luxcore.halt.noise_thresh_step)
		# Features include the number of paths or bounces (depending on engine selected) and denoising if enabled
		if scene.luxcore.config.engine == 'PATH':
			engine_name += '-Path'
			render_features = str(scene.luxcore.config.path.depth_total) + '+' + str(scene.luxcore.config.path.depth_diffuse) + '+' + str(scene.luxcore.config.path.depth_glossy) + '+' + str(scene.luxcore.config.path.depth_specular)
		else:
			engine_name += '-Bidir'
			render_features = str(scene.luxcore.config.bidir_path_maxdepth) + '+' + str(scene.luxcore.config.bidir_light_maxdepth)
		if scene.luxcore.denoiser.enabled:
			render_features += '+' + str(scene.luxcore.denoiser.type)
	
	else:
		engine_name = render_engine
		render_device = 'unknown'
		render_samples = 'unknown'
		render_features = 'unknown'
	
	# Get conditional project variables Item > Material > Node
	project_item = project_material = project_node = 'none'
	if view_layer and view_layer.objects.active:
		# Set active object
		obj = view_layer.objects.active
		
		# Set active object name
		project_item = sanitise_name(obj.name)
		
		if obj.active_material:
			# Set active material
			mat = obj.active_material
			
			# Set active material slot name
			project_material = sanitise_name(mat.name)
			
			if mat.use_nodes and mat.node_tree.nodes.active:
				# Set active node tree node
				node = mat.node_tree.nodes.active
				
				# Node label (if set)
				if len(node.label) > 0:
					project_node = node.label
				# Specific node types
				elif node.type == 'TEX_IMAGE' and node.image:
					project_node = node.image.name
				elif node.type == 'UVMAP':
					project_node = node.uv_map
				elif node.type == 'GROUP':
					project_node = node.node_tree.name
				elif node.type == 'MATH' or node.type == 'VECT_MATH':
					project_node = node.operation.replace("_", " ").title().replace(" ", "_")
				# Fallback (node name)
				else:
					project_node = node.name.replace(" ", "_")
				# Spaces are replaced with underscores only for the two naming options that are not user-defined
				project_node = sanitise_name(project_node)
	
	# Set node name to the Batch Render Target if active and available
	if settings.batch_active and settings.batch_type == 'IMAGES' and bpy.data.materials.get(settings.batch_images_material) and bpy.data.materials[settings.batch_images_material].node_tree.nodes.get(settings.batch_images_node):
		project_node = bpy.data.materials[settings.batch_images_material].node_tree.nodes.get(settings.batch_images_node).image.name
	
	# Remove file extension from image node names (this could be unhelpful when comparing renders with .psd versus .jpg texture sources)
	project_node = sub(r'\.\w{3,4}$', '', project_node)
	
	# Get current frame
	scene_frame = scene.frame_current
	
	# Get output serial number if not provided
	if serial < 0:
		serial = settings.output_file_serial
	
	
	
	# Unescape variables
	string = string.replace("{{", "{")
	string = string.replace("}}", "}")
	
	
	
	# Project variables
	string = string.replace("{project}", sanitise_name(os.path.splitext(os.path.basename(bpy.data.filepath))[0]))
	string = string.replace("{scene}", sanitise_name(scene.name))
	if view_layer:
		string = string.replace("{viewlayer}", sanitise_name(view_layer.name))
	# Active collection fallback if bpy.context is unavailable inside a handler
	if len(settings.batch_collection_name) > 0:
		collection_name = settings.batch_collection_name
	else:
		try:
			collection_name = bpy.context.collection.name
		except (AttributeError, RuntimeError):
			collection_name = scene.collection.name
	string = string.replace("{collection}", sanitise_name(collection_name))
	string = string.replace("{camera}", sanitise_name(scene.camera.name) if scene.camera else 'none')
	string = string.replace("{object}", "{item}") # Alternate variable naming convention
	string = string.replace("{item}", project_item)
	string = string.replace("{material}", project_material)
	string = string.replace("{node}", project_node)
	if len(socket) > 0: # Only enabled if a value is supplied
		string = string.replace("{socket}", sanitise_name(str(socket)))
	if len(scene.timeline_markers) > 0: # Only enabled if one or more timeline markers exist
		string = MARKER_TOKEN.sub(lambda mt: resolve_marker(scene, scene_frame, mt.group(1)), string)
	
	
	
	# Image variables
	scene_override = scene.render.image_settings if scene.render.image_settings.color_management == "OVERRIDE" else scene
	string = string.replace("{display}", scene_override.display_settings.display_device.replace(" ", "").replace(".", ""))
	string = string.replace("{space}", scene_override.view_settings.view_transform.replace(" ", ""))
	string = string.replace("{look}", scene_override.view_settings.look.replace(" ", "").replace("AgX-", "").replace("FalseColor-", ""))
	string = string.replace("{exposure}", str(scene_override.view_settings.exposure))
	string = string.replace("{gamma}", str(scene_override.view_settings.gamma))
	string = string.replace("{curves}", "Curves" if scene_override.view_settings.use_curve_mapping else "off")
	if scene_override.view_settings.use_white_balance:
		string = string.replace("{balance}", f"{int(scene_override.view_settings.white_balance_temperature)}K+{int(scene_override.view_settings.white_balance_tint)}".replace("+-", "-"))
	else:
		string = string.replace("{balance}", "off")
	string = string.replace("{compositing}", "Compositing" if scene.render.use_compositing else "off")
	
	
	
	# Rendering variables
	string = string.replace("{engine}", engine_name)
	string = string.replace("{device}", render_device)
	string = string.replace("{samples}", render_samples)
	string = string.replace("{features}", render_features)
	if float(render_time) >= 0.0: # Only enabled if a zero or positive value is supplied
		string = string.replace("{duration}", str(render_time) + 's')
		rH, rM, rS = seconds_to_strings(render_time)
		string = string.replace("{rtime}", rH + '-' + rM + '-' + rS)
		string = string.replace("{rH}", rH)
		string = string.replace("{rM}", rM)
		string = string.replace("{rS}", rS)
	
	
	
	# System variables
	string = string.replace("{host}", platform.node().split('.')[0])
	string = string.replace("{processor}", platform.processor()) # Alternate: platform.machine() provides the same information in many cases
	string = string.replace("{platform}", platform.platform())
	string = string.replace("{system}", platform.system().replace("Darwin", "macOS")) # Alternate: {os}
	string = string.replace("{release}", platform.mac_ver()[0] if platform.system() == "Darwin" else platform.release()) # Alternate: {system}
	string = string.replace("{python}", platform.python_version())
	string = string.replace("{blender}", bpy.app.version_string + '-' + bpy.app.version_cycle)
	
	
	
	# Identifier variables
	string = string.replace("{date}", datetime.datetime.now().strftime('%Y-%m-%d'))
	string = string.replace("{year}", "{y}") # Alternative variable
	string = string.replace("{y}", datetime.datetime.now().strftime('%Y'))
	string = string.replace("{month}", "{m}") # Alternative variable
	string = string.replace("{m}", datetime.datetime.now().strftime('%m'))
	string = string.replace("{day}", "{d}") # Alternative variable
	string = string.replace("{d}", datetime.datetime.now().strftime('%d'))
	string = string.replace("{time}", datetime.datetime.now().strftime('%H-%M-%S'))
	string = string.replace("{hour}", "{H}") # Alternative variable
	string = string.replace("{H}", datetime.datetime.now().strftime('%H'))
	string = string.replace("{minute}", "{M}") # Alternative variable
	string = string.replace("{M}", datetime.datetime.now().strftime('%M'))
	string = string.replace("{second}", "{S}") # Alternative variable
	string = string.replace("{S}", datetime.datetime.now().strftime('%S'))
	if serial >= 0: # Only enabled if a value is supplied
		string = string.replace("{serial}", format(serial, '04'))
	string = string.replace("{frame}", format(scene_frame, '04'))
	# Consider adding hash-mark support for inserting frames: sub(r'#+(?!.*#)', "", absolute_path)
	# Batch variables
	string = string.replace("{batch}", format(settings.batch_index, '04'))
	
	
	
	# Value properties (custom data stored on the scene, view layer, active object, or material)
	# Variables have already been unescaped from {{x0}} to {x0} above, so match single braces.
	# Reads from the scene and the resolved view_layer rather than bpy.context to stay safe
	# inside render handlers; any lookup failure falls back to 'none' so a render never breaks.
	property_pattern = r"\{([a-z])(\d)\}"
	active_object = view_layer.objects.active if view_layer else None
	def get_property_value(match):
		try:
			kind = match.group(1)
			property = f"{VALUE_NAME}{match.group(2)}"
			if kind == 's' and property in scene:
				value = scene[property]
			elif kind == 'v' and view_layer is not None and property in view_layer:
				value = view_layer[property]
			elif (kind == 'i' or kind == 'o') and active_object and property in active_object:
				value = active_object[property]
			elif kind == 'm' and active_object and active_object.active_material and property in active_object.active_material:
				value = active_object.active_material[property]
			else:
				value = 'none'
		except Exception:
			value = 'none'
		return sanitise_name(f"{value}")
	string = sub(property_pattern, get_property_value, string)
	
	
	
	# And done!
	return string



###########################################################################
# Copy string to clipboard

class RENDERKIT_OT_variable_copy(bpy.types.Operator):
	"""Copy variable to the clipboard"""
	bl_label = "Copy to clipboard"
	bl_idname = "renderkit.variable_copy"
	bl_options = {'REGISTER', 'INTERNAL'}
	
	string: bpy.props.StringProperty()
	close: bpy.props.BoolProperty()
	
	def invoke(self, context, event):
		context.window_manager.clipboard = self.string
		
		if self.close:
			# Close the popup panel by temporarily moving the mouse
			# This appears to be buggy in the Blender 4.2 beta
			x, y = event.mouse_x, event.mouse_y
			context.window.cursor_warp(10, 10)
			move_back = lambda: context.window.cursor_warp(x, y)
			bpy.app.timers.register(move_back, first_interval=0.001)
#			def return_mouse():
#				context.window.cursor_warp(x, y)
#			bpy.app.timers.register(return_mouse, first_interval=0.001)
		
		return {'FINISHED'}



###########################################################################
# Variable info popup and serial number UI
# •Variable list popup panel
# •Add variable list button and serial input at the top of the Render tab > Output panel
# •Add variable list button and serial input at the top of the Compositing workspace > Node tab > Properties panel

# Variable popup panel UI
class RENDERKIT_OT_variables_popup(bpy.types.Operator):
	"""List of the available variables"""
	bl_label = "Variables"
	bl_idname = "renderkit.variables_popup"
	bl_options = {'REGISTER', 'INTERNAL'}
	
	postrender: bpy.props.BoolProperty(default=False)
	noderender: bpy.props.BoolProperty(default=False)
	autoclose: bpy.props.BoolProperty(default=True)
	
	@classmethod
	def poll(cls, context):
		return True
	
	def execute(self, context):
		self.report({'INFO'}, "YES")
		return {'FINISHED'}
	
	def invoke(self, context, event):
		return context.window_manager.invoke_popup(self, width=520)
	
	def draw(self, context):
		layout = self.layout
		grid = self.layout.grid_flow(row_major=True, columns = 5, even_columns = True, even_rows = True)
		for item in VARIABLE_ARRAY:
			# Display headers
			if item.startswith('title,'):
				x = item.split(',')
				col = grid.column()
				col.label(text = x[1], icon = x[2])
			# Display list elements (filtering out time and node socket variables unless specifically enabled)
			elif (item not in ["{{duration}}", "{{rtime}}", "{{rH}},{{rM}},{{rS}}"] or self.postrender) and (item not in ["{{socket}}"] or self.noderender):
				if ',' in item:
					subrow = col.row(align = True)
					for subitem in item.split(','):
						ops = subrow.operator(RENDERKIT_OT_variable_copy.bl_idname, text=subitem, emboss=False)
						ops.string = subitem
						ops.close = self.autoclose
				else:
					ops = col.operator(RENDERKIT_OT_variable_copy.bl_idname, text=item, emboss=False)
					ops.string = item
					ops.close = self.autoclose
		layout.label(text='Click a variable to copy it to the clipboard', icon="COPYDOWN") # COPYDOWN PASTEDOWN



class RENDERKIT_OT_value_add(bpy.types.Operator):
	"""Add custom property to the specified target"""
	bl_label = "Add Property"
	bl_idname = "renderkit.value_add"
	bl_options = {'REGISTER', 'INTERNAL'}
	
	target_type: bpy.props.StringProperty()
	target_name: bpy.props.StringProperty()
	prop_name: bpy.props.StringProperty()
#	value: bpy.props.FloatProperty(default=0.0)
	
	def invoke(self, context, event):
		target = None
		if self.target_type == 'SCENE':
			target = context.scene
		elif self.target_type == 'VIEW_LAYER':
			target = context.view_layer
		elif self.target_type == 'OBJECT' and context.view_layer.objects.active:
			target = context.view_layer.objects.active
		elif self.target_type == 'MATERIAL' and context.view_layer.objects.active and context.view_layer.objects.active.active_material:
			target = context.view_layer.objects.active.active_material
		else:
			self.report({'ERROR'}, "Invalid target")
			return {'CANCELLED'}
		
		# Create and set the property
#		set_renderkit_property(target, self.index, self.value)
		target[self.prop_name] = 0.0
		return {'FINISHED'}





###########################################################################
# Value Editor

# Value editing UI
def draw_value_ui(self, context, layout, popup = False, column_count = 1):
	grid = layout.grid_flow(row_major=True, columns = column_count, even_columns = True, even_rows = False)
	
	# Set first-property tracker to ensure just one "add property" button is added to each column
	property_first = False
	
	for item in VALUE_ARRAY:
		
		# Display headers
		if item.startswith('title,'):
			x = item.split(',')
			col = grid.column()
			col.label(text = x[1], icon = x[2])
			# Reset the property button tracking
			property_first = False
			
		# Display list elements
		else:
			# Define target element
			target = None
			target_name = None
			target_type = None
			
			if item.startswith('{{s') and context.scene:
				target = context.scene
				target_type = 'SCENE'
				target_path = 'scene'
			elif item.startswith('{{v') and context.view_layer:
				target = context.view_layer
				target_type = 'VIEW_LAYER'
				target_path = 'view_layer'
			elif item.startswith('{{i') and context.view_layer and context.view_layer.objects.active:
				target = context.view_layer.objects.active
				target_type = 'OBJECT'
				target_path = 'view_layer.objects.active'
			elif item.startswith('{{m') and context.view_layer and context.view_layer.objects.active and context.view_layer.objects.active.active_material:
				target = context.view_layer.objects.active.active_material
				target_type = 'MATERIAL'
				target_path = 'view_layer.objects.active.active_material'

			if target is None:
				continue

			if target != None:
				target_name = target.name
			
			# Get the property number
			number = sub("\\D", "", item)
			
			# Define the property name
			property_name = f"{VALUE_NAME}{number}"
			
			# Check for existing property
			if property_name in target:
				# Start a new row in the column
				row = col.row()
				
				# Left side
				split = col.split(factor=0.25, align=True)
				label_row = split.row()
				label_row.alignment = 'RIGHT'
				
				# Copy variable name button
				ops = label_row.operator(RENDERKIT_OT_variable_copy.bl_idname, text=item, emboss=False)
				ops.string = item
				if popup:
					ops.close = self.autoclose
				
				# Right side
				value_row = split.row(align=True)
				value_column = value_row.column(align=True)
				
				# Display property value field
				value_column.prop(target, f'["{property_name}"]', text="")
				
				# Create sub-row
				operator_row = value_row.row(align=True)
				operator_row.alignment = 'RIGHT'
				
				# Edit property button
				props = operator_row.operator("wm.properties_edit", text="", icon='PREFERENCES', emboss=False)
				props.data_path = target_path
				props.property_name = property_name
				
				# Remove property button
				props = operator_row.operator("wm.properties_remove", text="", icon='X', emboss=False)
				props.data_path = target_path
				props.property_name = property_name
			
			# If no property exists, and no button exists yet, add a button
			elif not property_first:
				row = col.row()
				
				# Add property button
				prop = row.operator(RENDERKIT_OT_value_add.bl_idname, text="Add property variable", icon='ADD', emboss=True)
				prop.target_name = target_name
				prop.target_type = target_type
				prop.prop_name = property_name
				
				# Update property status
				property_first = True



# Value editing popup panel
class RENDERKIT_OT_values_popup(bpy.types.Operator):
	"""List of the available value properties"""
	bl_label = "Values"
	bl_idname = "renderkit.values_popup"
	bl_options = {'REGISTER', 'INTERNAL'}
	
	autoclose: bpy.props.BoolProperty(default=True)
	
	@classmethod
	def poll(cls, context):
		return True
	
	def execute(self, context):
		self.report({'INFO'}, "YES")
		return {'FINISHED'}
	
	def invoke(self, context, event):
		return context.window_manager.invoke_popup(self, width=520)
	
	def draw(self, context):
		layout = self.layout
		draw_value_ui(self, context, layout, popup = True, column_count = 3)
		layout.label(text='Click a variable to copy it to the clipboard', icon="COPYDOWN") # COPYDOWN PASTEDOWN



# Value editing 3D View panel
class RENDERKIT_PT_value_editor_3dview(bpy.types.Panel):
	bl_idname = "RENDERKIT_PT_value_editor_3dview"
	bl_label = "Render Values"
	bl_space_type = 'VIEW_3D'
	bl_region_type = 'UI'
	bl_category = 'Launch'
	bl_order = 40
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "variable_category"
	
	@classmethod
	def poll(cls, context):
		return context.preferences.addons[__package__].preferences.render_variable_enable
	
	def draw(self, context):
		layout = self.layout
		draw_value_ui(self, context, layout, popup = False, column_count = 1)





###########################################################################
# Global variable and values button bar UI panels

def renderkit_variable_ui(layout, context, paths="", postrender=True, noderender=True, autoclose=True, customserial=False, align=False):
	prefs = context.preferences.addons[__package__].preferences
	settings = context.scene.renderkit_settings
	
	# UI layout for Node Properties
#	layout = self.layout
	
	# VARIABLES BAR
	bar = layout.row(align=align)
	
	# Variable list popup button
	ops = bar.operator(RENDERKIT_OT_variables_popup.bl_idname, text = "Variables", icon = "LINENUMBERS_OFF")
	ops.postrender = postrender
	ops.noderender = noderender
	ops.autoclose = autoclose
	
	# Value list popup button
	ops = bar.operator(RENDERKIT_OT_values_popup.bl_idname, text = "Values", icon = "PROPERTIES") # PROPERTIES LINENUMBERS_ON
	
	# Local project serial number
	input = bar.column()
	if not '{serial}' in paths:
		input.active = False
		input.enabled = False
	if customserial:
		if prefs.override_autosave_render:
			input.prop(prefs, 'file_serial_global', text='serial')
		else:
			input.prop(settings, 'file_serial', text='serial')
	else:
		input.prop(settings, 'output_file_serial', text='serial')



# Render output UI
def render_variables_output_panel(self, context):
	prefs = context.preferences.addons[__package__].preferences
	settings = context.scene.renderkit_settings
	
	if not (False) and prefs.render_variable_enable:
		# Variable list UI
		renderkit_variable_ui(self.layout, context, paths=bpy.context.scene.render.filepath, postrender=False, noderender=False, autoclose=True)



# Node output UI
def render_variables_node_panel(self, context):
	prefs = context.preferences.addons[__package__].preferences
	settings = context.scene.renderkit_settings
	compositing = context.scene.node_tree if bpy.app.version < tuple([5,0,0]) else context.scene.compositing_node_group
	
	if not (False) and prefs.render_variable_enable and compositing:
		True if tuple([5,0,0]) > bpy.app.version else False
		active_node = compositing.nodes.active
		
		# Check if the node is a File Output node
		if isinstance(active_node, bpy.types.CompositorNodeOutputFile):
			# Get file path and all output file names from the current active node
			# Blender 5.0 changes the naming conventions for compositing trees and file output nodes
			# Old: bpy.context.scene.node_tree.nodes[5].file_slots[3].path
			# New: bpy.context.scene.compositing_node_group.nodes[5].file_output_items[3].name
			if bpy.app.version < tuple([5,0,0]):
				paths = [compositing.nodes.active.base_path]
				output_ports = compositing.nodes.active.file_slots
				for output_port in output_ports:
					paths.append(output_port.path)
				paths = ''.join(paths)
			else:
				paths = [compositing.nodes.active.directory]
				output_ports = compositing.nodes.active.file_output_items
				for output_port in output_ports:
					paths.append(output_port.name)
				paths = ''.join(paths)
			
			# Variable list UI
			renderkit_variable_ui(self.layout, context, paths=paths, postrender=False, noderender=False, autoclose=True)





###########################################################################
# Addon registration functions
# •Define classes being registered
# •Registration function
# •Unregistration function
			
classes = [
	RENDERKIT_OT_variable_copy,
	RENDERKIT_OT_value_add,
	RENDERKIT_OT_variables_popup,
	RENDERKIT_OT_values_popup
]

# Registered from the tab category set in the extension preferences
panels = [RENDERKIT_PT_value_editor_3dview]

def register():
	# Register classes
	for cls in classes:
		bpy.utils.register_class(cls)
	
	# Register panels
	utility_panel.register_panels(panels)
	
	# Add variable popup UI
	bpy.types.RENDER_PT_output.prepend(render_variables_output_panel)
	bpy.types.NODE_PT_active_node_properties.prepend(render_variables_node_panel)

def unregister():
	# Remove variable popup UI
	bpy.types.NODE_PT_active_node_properties.remove(render_variables_node_panel)
	bpy.types.RENDER_PT_output.remove(render_variables_output_panel)
	
	# Deregister panels
	utility_panel.unregister_panels(panels)
	
	# Deregister classes
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
