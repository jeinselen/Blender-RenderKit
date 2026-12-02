import bpy
import os
import time

# Internal imports
from .render_variables import replace_variables, renderkit_variable_ui
from .utility_filecheck import check_existing_and_increment
from .utility_notifications import render_notifications
from .utility_time import seconds_to_readable
from . import utility_data
from . import utility_panel

# ImageMagick processing
import subprocess

# Object types that may contain or generate mesh content (directly or via Geometry Nodes modifiers)
RENDER_NODE_ITEM_TYPES = {'MESH', 'CURVE', 'SURFACE', 'META', 'FONT', 'CURVES', 'POINTCLOUD', 'VOLUME'}

# Names of the temporary datablocks created during a bake
TEMP_OBJECT_NAME = "RenderKit_RenderNodeTemp"
TEMP_MESH_NAME = "RenderKit_RenderNodeTemp"
TEMP_IMAGE_NAME = "RenderKit_RenderNodeImage"

# Reason (2-3 words) the Render Node button can't be used, or None when everything is valid
def render_node_invalid_reason(context):
	scene = context.scene
	settings = scene.renderkit_settings
	obj = context.active_object
	
	if not hasattr(scene, 'cycles'):
		return "Needs Cycles"
	if not obj or obj.type not in RENDER_NODE_ITEM_TYPES:
		return "Invalid Object"
	if obj.hide_select or obj.hide_get() or obj.hide_viewport or obj.hide_render:
		return "Hidden Object"
	if not obj.active_material or not obj.active_material.node_tree:
		return "No Material"
	node = context.active_node
	if not node:
		return "No Node"
	if settings.node_output not in [output.name for output in node.outputs]:
		return "No Output"
	uv_layers = getattr(obj.data, 'uv_layers', None)
	if uv_layers is not None and not uv_layers.get(settings.node_uvmap):
		return "No UV Map"
	return None

# Reset settings after bake success or failure
class _BakeState:
	"""Restore everything temporarily changed by a node bake."""
	def __init__(self, context, obj):
		self.context = context
		self.obj = obj
		self.scene = context.scene
		self.node_tree = obj.active_material.node_tree
		self.selected_objects = [item for item in context.view_layer.objects if item.select_get()]
		self.active_object = context.view_layer.objects.active
		self.selected_nodes = [node for node in self.node_tree.nodes if node.select]
		self.active_node = self.node_tree.nodes.active
		self.uv_layers = getattr(obj.data, 'uv_layers', None)
		self.active_uv = self.uv_layers.active if self.uv_layers is not None else None
		self.bake_obj = None
		self.bake_mesh = None
		self.image = None
		self.nodes = []
		self.scene_values = [
			(self.scene.render, 'engine', self.scene.render.engine),
			(self.scene.render, 'film_transparent', self.scene.render.film_transparent),
			(self.scene.cycles, 'device', self.scene.cycles.device),
			(self.scene.cycles, 'samples', self.scene.cycles.samples),
			(self.scene.cycles, 'bake_type', self.scene.cycles.bake_type),
			(self.scene.render.bake, 'normal_space', self.scene.render.bake.normal_space),
			(self.scene.render.bake, 'view_from', self.scene.render.bake.view_from),
			(self.scene.render.bake, 'target', self.scene.render.bake.target),
			(self.scene.render.bake, 'margin', self.scene.render.bake.margin),
			(self.scene.render.bake, 'use_clear', self.scene.render.bake.use_clear),
			(self.scene.render.bake, 'use_selected_to_active', self.scene.render.bake.use_selected_to_active),
			(self.scene.render.bake, 'use_split_materials', self.scene.render.bake.use_split_materials),
		]
	
	def __enter__(self):
		return self
	
	def __exit__(self, exc_type, exc_value, traceback):
		# Attempt every restoration; report (but never raise) any incomplete cleanup so a saved bake isn't reported as failed
		errors = []
		def restore(action):
			try:
				action()
			except Exception as exc:
				errors.append(str(exc))
		
		for node in reversed(self.nodes):
			restore(lambda node=node: self.node_tree.nodes.remove(node))
		if self.image is not None:
			restore(lambda: bpy.data.images.remove(self.image))
		if self.bake_obj is not None:
			restore(lambda: bpy.data.objects.remove(self.bake_obj))
		if self.bake_mesh is not None:
			restore(lambda: bpy.data.meshes.remove(self.bake_mesh))
		# The view layer keeps an empty entry for the removed temporary object until it's updated, which breaks the selection restore below
		if self.bake_obj is not None:
			restore(self.context.view_layer.update)
		for owner, name, value in self.scene_values:
			restore(lambda owner=owner, name=name, value=value: setattr(owner, name, value))
		if self.uv_layers is not None:
			restore(lambda: setattr(self.uv_layers, 'active', self.active_uv))
		restore(lambda: [setattr(node, 'select', node in self.selected_nodes) for node in self.node_tree.nodes])
		restore(lambda: setattr(self.node_tree.nodes, 'active', self.active_node))
		restore(lambda: [item.select_set(item in self.selected_objects) for item in self.context.view_layer.objects])
		restore(lambda: setattr(self.context.view_layer.objects, 'active', self.active_object))
		if errors:
			print("Render Kit — Render Node cleanup incomplete: " + "; ".join(errors))
		return False



class RENDERKIT_OT_node_render(bpy.types.Operator):
	bl_idname = "renderkit.node_render"
	bl_label = "Render Node"
	bl_options = {'REGISTER', 'UNDO'}
	
	def invoke(self, context, event):
			return context.window_manager.invoke_props_dialog(self)
	
	def draw(self, context):
		try:
			layout = self.layout
			layout.label(text="Blender will be unresponsive while rendering")
		except Exception as exc:
			print(str(exc) + ' | Error in Render Kit — Render Node confirmation header')
	
	def set_progress(self, context, value, message):
		"""Update the progress indicator and status bar message (progress is only drawn when the interface redraws)"""
		try:
			context.window_manager.progress_update(value)
			if context.workspace:
				context.workspace.status_text_set(f"Render Kit — Render Node: {message}")
		except Exception:
			pass
	
	def end_progress(self, context):
		try:
			context.window_manager.progress_end()
			if context.workspace:
				context.workspace.status_text_set(None)
		except Exception:
			pass
	
	def execute(self, context):
		prefs = context.preferences.addons[__package__].preferences
		settings = context.scene.renderkit_settings
		scene = context.scene
		
		# Reset serial tracking
		utility_data.render_set_serial(False)
		
		# Check that the Cycles add-on is enabled (baking reads and writes scene.cycles)
		if not hasattr(scene, 'cycles'):
			self.report({'ERROR'}, "Render Kit — Render Node requires the Cycles add-on to be enabled")
			return {'CANCELLED'}
		
		# Check for active item that may have mesh content
		obj = context.active_object
		if not obj or obj.type not in RENDER_NODE_ITEM_TYPES or obj.hide_select or obj.hide_get() or obj.hide_viewport or obj.hide_render:
			self.report({'ERROR'}, "Render Kit — Render Node no active compatible object selected or is hidden")
			return {'CANCELLED'}
		
		# Check for an active material with a node tree
		if not obj.active_material or not obj.active_material.node_tree:
			self.report({'ERROR'}, "Render Kit — Render Node active item has no material with a node tree")
			return {'CANCELLED'}
		
		# Check for active node
		source_node = context.active_node
		if not source_node:
			self.report({'ERROR'}, "Render Kit — Render Node no active node selected")
			return {'CANCELLED'}
		
		# Check if the selected output exists
		if settings.node_output not in [output.name for output in source_node.outputs]:
			self.report({'ERROR'}, f"Render Kit — Render Node output '{settings.node_output}' not found")
			return {'CANCELLED'}
		
		# Check for selected UV map
		# Non-mesh items have no UV layers on their base data (the map may come from Geometry Nodes), so the name is passed to the bake directly
		uv_layers = getattr(obj.data, 'uv_layers', None)
		uvmap = uv_layers.get(settings.node_uvmap) if uv_layers is not None else None
		if uv_layers is not None and not uvmap:
			self.report({'ERROR'}, f"Render Kit — Render Node UV map '{settings.node_uvmap}' not found")
			return {'CANCELLED'}
		
		# Progress feedback (the bake blocks the interface, so show progress in the status bar)
		window_manager = context.window_manager
		window_manager.progress_begin(0, 100)
		self.set_progress(context, 0, "Preparing")
		
		try:
			with _BakeState(context, obj) as state:
				obj.select_set(True)
				
				# Get the file path and do the initial variable replacement
				# Because mesh and texture data are generally organised in different locations, Delivery Kit location wasn't added here
				file_path = os.path.join(settings.node_filepath, settings.node_filename) + '.' + settings.node_format.replace("OPEN_EXR", "EXR").lower()
				file_path = replace_variables(scene, file_path) # Must be completed before the active nodes change
				
				# Get the output socket by name
				original_node_output = {output.name: output for output in source_node.outputs}
				output_socket = original_node_output[settings.node_output]
				
				# Set active output type
				output_type = 'COMBINED' if output_socket.type == 'SHADER' else ('NORMAL' if output_socket.type == 'VECTOR' and output_socket.name == 'Normal' else 'EMIT')
				
				# Set active UV map
				if uvmap:
					uv_layers.active = uvmap
				
				# The bake operator only accepts mesh objects as the active item
				# Curves, text, etc. are baked through a temporary mesh object built from their evaluated geometry (including Geometry Nodes output)
				if obj.type != 'MESH':
					mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(context.evaluated_depsgraph_get()))
					state.bake_mesh = mesh
					if mesh is not None:
						mesh.name = TEMP_MESH_NAME
					if mesh is None or len(mesh.polygons) == 0:
						self.report({'ERROR'}, "Render Kit — Render Node item does not generate any mesh faces to bake")
						return {'CANCELLED'}
					if not mesh.uv_layers.get(settings.node_uvmap):
						self.report({'ERROR'}, f"Render Kit — Render Node UV map '{settings.node_uvmap}' not found in the generated mesh")
						return {'CANCELLED'}
					mesh.uv_layers.active = mesh.uv_layers[settings.node_uvmap]
					active_material = obj.active_material
					if len(mesh.materials) == 0:
						mesh.materials.append(active_material)
					else:
						for index in range(len(mesh.materials)):
							mesh.materials[index] = active_material
					bake_obj = bpy.data.objects.new(TEMP_OBJECT_NAME, mesh)
					state.bake_obj = bake_obj
					bake_obj.matrix_world = obj.matrix_world
					scene.collection.objects.link(bake_obj)
					context.view_layer.update()
					for item in state.selected_objects:
						item.select_set(False)
					bake_obj.select_set(True)
					context.view_layer.objects.active = bake_obj
				
				# Create render image
				image = bpy.data.images.new(
					name=TEMP_IMAGE_NAME,
					width=settings.node_resolution_x,
					height=settings.node_resolution_y,
					alpha=True,
					float_buffer=True,
					tiled=False)
				state.image = image
				# New images default to opaque black; start fully transparent so uncovered UV space stays empty
				image.generated_color = (0.0, 0.0, 0.0, 0.0)
				if settings.node_format != 'OPEN_EXR':
					image.use_half_precision = True
				
				# Use the same tree reference for creation and cleanup.
				node_tree = state.node_tree
				
				# Create temporary output, and image nodes for rendering
				output_node = node_tree.nodes.new(type='ShaderNodeOutputMaterial')
				state.nodes.append(output_node)
				output_node.select = True
				node_tree.nodes.active = output_node
				
				image_node = node_tree.nodes.new(type='ShaderNodeTexImage')
				state.nodes.append(image_node)
				image_node.image = image
				image_node.select = True
				node_tree.nodes.active = image_node
				
				# Connect source node output socket to output node input socket, with intermediary nodes as needed
				emission_node = False
				diffuse_node = False
				if output_socket:
					if output_type == 'EMIT':
						emission_node = node_tree.nodes.new(type='ShaderNodeEmission')
						state.nodes.append(emission_node)
						node_tree.links.new(output_socket, emission_node.inputs[0])
						node_tree.links.new(emission_node.outputs[0], output_node.inputs[0])
					elif output_type == 'NORMAL':
						diffuse_node = node_tree.nodes.new(type='ShaderNodeBsdfDiffuse')
						state.nodes.append(diffuse_node)
						node_tree.links.new(output_socket, diffuse_node.inputs[2])
						node_tree.links.new(diffuse_node.outputs[0], output_node.inputs[0])
					else:
						node_tree.links.new(output_socket, output_node.inputs[0])
				else:
					self.report({'ERROR'}, "Render Kit — Render Node could not find the selected output socket")
					return {'CANCELLED'}
				
				# Set bake settings
				scene.render.engine = 'CYCLES'
				scene.render.film_transparent = True
				scene.cycles.device = 'GPU' if settings.node_render_device == 'GPU' else 'CPU'
				scene.cycles.samples = settings.node_samples
				scene.cycles.bake_type = output_type
				scene.render.bake.normal_space = 'TANGENT'
				scene.render.bake.view_from = 'ABOVE_SURFACE'
				scene.render.bake.target = 'IMAGE_TEXTURES'
				scene.render.bake.margin = settings.node_margin
				scene.render.bake.use_clear = False
				scene.render.bake.use_selected_to_active = False
				scene.render.bake.use_split_materials = False
				
				# Set color space override (prefer Blender 5.3+ OCIO-independent interop_id, fall back to name)
				target_colorspace = None
				if settings.node_colorspace != 'AUTO':
					target_colorspace = settings.node_colorspace
				elif output_type == 'NORMAL' or source_node.label.lower() == 'normal' or source_node.label.lower() == 'orm':
					target_colorspace = 'Non-Color'
				if target_colorspace:
					interop_map = {'sRGB': 'srgb_rec709_display', 'Non-Color': 'data'}
					interop_id = interop_map.get(target_colorspace)
					if interop_id and hasattr(image.colorspace_settings, 'interop_id'):
						try:
							image.colorspace_settings.interop_id = interop_id
						except Exception:
							pass
					if getattr(image.colorspace_settings, 'interop_id', 'NONE') != interop_id:
						image.colorspace_settings.name = target_colorspace
				
				# Start render time
				utility_data.render_set_start_time(time.time())
				
				# Render to image
				self.set_progress(context, 10, f"Baking {settings.node_resolution_x}×{settings.node_resolution_y} at {settings.node_samples} samples")
				result = bpy.ops.object.bake(type=output_type, uv_layer=settings.node_uvmap)
				if 'FINISHED' not in result:
					raise RuntimeError(f"bake returned {result}")
				
				# Track serial usage; commit the increment only after the image saves.
				serial_used = '{serial}' in file_path
				if serial_used:
					utility_data.render_set_serial(True)
				
				# Calculate render
				render_time = round(time.time() - utility_data.render_get_start_time(), 2)
				
				# Replace variables (part two, this time with all of the custom elements)
				file_path = replace_variables(scene, file_path, render_time=render_time, socket=settings.node_output)
				
				# Check for existing directory and files
				file_path = check_existing_and_increment(file_path, overwrite=settings.node_overwrite)
				
				# Save texture file
				self.set_progress(context, 85, "Saving")
				image.filepath_raw = file_path
				image.file_format = settings.node_format
				image.save()
				if serial_used:
					settings.output_file_serial += 1
					utility_data.render_set_serial(False)
				
				# Process output file with ImageMagick (mip flooding)
				if settings.node_postprocess != "NONE" and prefs.magick_exists:
					absolute_path = bpy.path.abspath(file_path)
					blend = settings.node_postprocess == "BLEND"
					# Pyramid scaling reference: https://imagemagick.org/Usage/canvas/#sparse-color
					# Mip flooding reference: https://www.artstation.com/blogs/secarri/XOBq/the-god-of-war-texture-optimization-algorithm-mip-flooding
					magick_command = [prefs.magick_location, absolute_path, '-channel', 'alpha', '-threshold', '99%', '+channel']
					# Repeated pyramid-scaling group (threshold differs between blend and flood modes)
					magick_command += ['(', '+clone', '-filter', 'Gaussian', '-resize', '50%', '-channel', 'alpha', '-threshold', '1%' if blend else '12.5%', '+channel', ')'] * 10
					magick_command += ['-layers', 'RemoveDups', '-filter', 'Gaussian' if blend else 'Point']
					magick_command += ['-resize', str(settings.node_resolution_x) + 'x' + str(settings.node_resolution_y) + '!', '-reverse']
					if blend:
						magick_command += ['-channel', 'alpha', '-gamma', '4', '+channel']
					magick_command += ['-background', 'None', '-flatten', '-alpha', 'off', absolute_path]
					
					# Print command to the terminal
					print(f'ImageMagick command: {magick_command}')
					
					# Run ImageMagick command in a new process
					try:
						subprocess.Popen(magick_command)
					except Exception as exc:
						print(str(exc) + " | Error in Render Kit: failed to process ImageMagick command")
				
				# Calculate render + processing time
				# When enabled, the reported time below and the saved time above will differ
				render_time = round(time.time() - utility_data.render_get_start_time(), 2)
		
		except Exception as exc:
			utility_data.render_set_serial(False)
			self.report({'ERROR'}, f"Render Kit — Render Node failed: {exc}")
			return {'CANCELLED'}
		finally:
			self.end_progress(context)
		
		# Provide success feedback
		self.report({'INFO'}, f"Node render saved to {file_path}")
		self.show_completion_popup(context, file_path, render_time)
		render_notifications(scene, render_time)
		
		return {'FINISHED'}
	
	def show_completion_popup(self, context, filepath, render_time):
		# Opening a popup without a window (background mode or scripted calls) crashes Blender
		if bpy.app.background or context.window is None:
			return
		def draw(self, context):
			self.layout.label(text=filepath)
		context.window_manager.popup_menu(draw, title="Render Node Completed " + seconds_to_readable(render_time), icon='NODE_TEXTURE') # NODE NODE_SEL NODETREE NODE_TEXTURE SHADING_RENDERED SHADING_TEXTURE



###########################################################################
# UI rendering classes

class RENDERKIT_PT_node_render(bpy.types.Panel):
	bl_label = "Render Node"
	bl_idname = "RENDERKIT_PT_node_render"
	bl_space_type = 'NODE_EDITOR'
	bl_region_type = 'UI'
	bl_category = 'Node'
	bl_order = 40
	bl_options = {'DEFAULT_CLOSED'}
	category_preference = "node_category"
	
	@classmethod
	def poll(cls, context):
		prefs = context.preferences.addons[__package__].preferences
#		obj = context.active_object
		return (prefs.node_enable and context.space_data.tree_type == 'ShaderNodeTree' and context.object is not None and context.object.active_material is not None and context.active_object and context.active_object.type in RENDER_NODE_ITEM_TYPES and context.active_node)
	
	def draw(self, context):
		settings = context.scene.renderkit_settings
		layout = self.layout
		
		# Baking requires the Cycles add-on
		if not hasattr(context.scene, 'cycles'):
			layout.label(text="Requires the Cycles add-on", icon='ERROR')
			layout = layout.column()
			layout.active = False
			layout.enabled = False
		
		# Primary settings
		if hasattr(context.active_object.data, 'uv_layers'):
			layout.prop_search(settings, "node_uvmap", context.active_object.data, "uv_layers")
		else:
			layout.prop(settings, "node_uvmap")
		layout.prop_search(settings, "node_output", context.active_node, "outputs")
		
		# Render node button (disabled with a short reason when something is invalid)
		button = layout.row()
		reason = render_node_invalid_reason(context)
		if reason:
			button.active = False
			button.enabled = False
		button.operator(RENDERKIT_OT_node_render.bl_idname, text=reason if reason else RENDERKIT_OT_node_render.bl_label)
		
		# Additional settings
		header, panel = layout.panel("node_render_subpanel", default_closed=True)
		header.label(text="Settings")
		if panel:
			# Variable list UI
			filepath = settings.node_filepath + settings.node_filename
			renderkit_variable_ui(panel, context, paths=filepath, postrender=False, noderender=True)
			
			# Output filepath
			panel.prop(settings, "node_filepath", text='')
			panel.prop(settings, "node_filename", text='')
#			grid = panel.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True, align=False)
			# Row 1
#			grid.label(text='Formatting', icon='IMAGE_PLANE') # FILE_IMAGE IMAGE_PLANE FILE CURRENT_FILE
#			grid.separator()
#			grid.separator()
			panel.prop(settings, "node_overwrite")
			# Row 2
			row = panel.row()
			row.prop(settings, "node_format", expand=True)
			# Row 3
			row = panel.row()
			row.prop(settings, "node_colorspace", expand=True)
			
			
			
			# RENDERING
			panel.separator(factor=2.0)
			panel.label(text='Rendering', icon='NODE_TEXTURE') # IMAGE TEXTURE NODE_TEXTURE
			row = panel.row()
			row.prop(settings, "node_render_device", expand=True)
			grid = panel.grid_flow(row_major=True, columns=2, even_columns=True, even_rows=True, align=True)
			grid.prop(settings, "node_resolution_x", text='X')
			grid.prop(settings, "node_resolution_y", text='Y')
			grid.prop(settings, "node_samples")
			grid.prop(settings, "node_margin")
			
			
			
			# POST PROCESSING
			panel.separator(factor=2.0)
			panel.label(text='Post Processing', icon='IMAGE') # IMAGE NODE_COMPOSITING
			row = panel.row()
			row.prop(settings, "node_postprocess", expand=True)



# Class Registration

#def menu_func(self, context):
#	self.layout.operator(RENDERKIT_OT_node_render.bl_idname)

classes = [RENDERKIT_OT_node_render]

# Registered from the tab category set in the extension preferences
panels = [RENDERKIT_PT_node_render]

def register():
	# Register classes
	for cls in classes:
		bpy.utils.register_class(cls)
	
	# Register panels
	utility_panel.register_panels(panels)
#	bpy.types.NODE_MT_context_menu.append(menu_func)

def unregister():
	# Deregister panels
	utility_panel.unregister_panels(panels)
	
	# Deregister classes
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
#	bpy.types.NODE_MT_context_menu.remove(menu_func)
