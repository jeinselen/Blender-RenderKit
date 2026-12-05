import bpy

###########################################################################
# Render Proxy Animation primary functionality classes

class RENDERKIT_OT_proxy_animation(bpy.types.Operator):
	bl_idname = "renderkit.proxy_animation"
	bl_label = "Render Proxy Animation"
	bl_description = "Temporarily reduce render quality for quickly creating animation proxies"
	
	def execute(self, context):
		prefs = context.preferences.addons[__package__].preferences
		scene = context.scene
		
		# Save original render engine settings
		original_render_engine = scene.render.engine
		original_render_samples = scene.eevee.taa_render_samples
		
		# Save original file format settings
		# (multilayer EXR is a media type in Blender 5.2+, and file_format can't be assigned to it)
		original_media_type = getattr(scene.render.image_settings, 'media_type', None)
		original_format = scene.render.image_settings.file_format
		original_colormode = scene.render.image_settings.color_mode
		original_colordepth = scene.render.image_settings.color_depth
		
		# Save original resolution multiplier settings
		original_resolution_multiplier = scene.render.resolution_percentage
		
		# Save original nodal compositing settings
		original_compositing = scene.render.use_compositing
		
		try:
			# Override render engine settings
			scene.render.engine = prefs.proxy_render_engine
			# Samples only apply to EEVEE (other engines ignore or don't have this setting)
			if prefs.proxy_render_engine == 'BLENDER_EEVEE':
				scene.eevee.taa_render_samples = prefs.proxy_render_samples
			
			# Override original file format settings
			image_settings = scene.render.image_settings
			if prefs.proxy_format == 'OPEN_EXR_MULTILAYER':
				if original_media_type is not None:
					image_settings.media_type = 'MULTI_LAYER_IMAGE'
				else:
					image_settings.file_format = 'OPEN_EXR_MULTILAYER'
			else:
				# Single images can't use a multilayer (or video) media type
				if original_media_type is not None and original_media_type != 'IMAGE':
					image_settings.media_type = 'IMAGE'
				image_settings.file_format = prefs.proxy_format
			
			# Override original resolution multiplier settings
			scene.render.resolution_percentage = prefs.proxy_resolution_multiplier
			
			# Override original nodal compositing settings
			if prefs.proxy_compositing == "ON":
				scene.render.use_compositing = True
			elif prefs.proxy_compositing == "OFF":
				scene.render.use_compositing = False
			
			# Render
			bpy.ops.render.render(animation=True, use_viewport=True)
		
		finally:
			# Restore original settings, even if the override or render failed
			# Each step is isolated so one failure can't skip the rest
			def restore(owner, name, value):
				try:
					setattr(owner, name, value)
				except Exception as exc:
					print(f"Render Kit — Render Proxy failed to restore {name}: {exc}")
			
			# Restore original render engine settings
			restore(scene.render, 'engine', original_render_engine)
			restore(scene.eevee, 'taa_render_samples', original_render_samples)
			
			# Restore original file format settings
			# (media type first; file_format can't be assigned while it's multilayer)
			if original_media_type is not None:
				restore(scene.render.image_settings, 'media_type', original_media_type)
			if original_media_type in (None, 'IMAGE'):
				restore(scene.render.image_settings, 'file_format', original_format)
			restore(scene.render.image_settings, 'color_mode', original_colormode)
			restore(scene.render.image_settings, 'color_depth', original_colordepth)
			
			# Restore original resolution multiplier settings
			restore(scene.render, 'resolution_percentage', original_resolution_multiplier)
			
			# Restore original nodal compositing settings
			restore(scene.render, 'use_compositing', original_compositing)
		
		return {'FINISHED'}

###########################################################################
# Menu UI rendering class

def render_proxy_menu_item(self,context):
	try:
		if context.preferences.addons[__package__].preferences.proxy_enable:
			layout = self.layout
			layout.operator(RENDERKIT_OT_proxy_animation.bl_idname, text="Render Proxy Animation", icon='RENDER_ANIMATION')
	except Exception as exc:
		print(str(exc) + " Render Kit | Error in Topbar Mt Render when adding to menu")



###########################################################################
# Addon registration functions
# •Define classes being registered
# •Define keymap array
# •Registration function
# •Unregistration function

classes = (RENDERKIT_OT_proxy_animation,)

keymaps = []

def register():
	# Register classes
	for cls in classes:
		bpy.utils.register_class(cls)

	# Add menu item
	bpy.types.TOPBAR_MT_render.prepend(render_proxy_menu_item)

	# Add keymaps for proxy rendering
	wm = bpy.context.window_manager
	kc = wm.keyconfigs.addon
	if kc:
		km = wm.keyconfigs.addon.keymaps.new(name='Screen Editing', space_type='EMPTY')
		kmi = km.keymap_items.new(RENDERKIT_OT_proxy_animation.bl_idname, 'RET', 'PRESS', ctrl=True, alt=True, shift=True)
		keymaps.append((km, kmi))
	if kc:
		km = wm.keyconfigs.addon.keymaps.new(name='Screen Editing', space_type='EMPTY')
		kmi = km.keymap_items.new(RENDERKIT_OT_proxy_animation.bl_idname, 'RET', 'PRESS', oskey=True, alt=True, shift=True)
		keymaps.append((km, kmi))

def unregister():
	# Remove keymaps
	for km, kmi in keymaps:
		km.keymap_items.remove(kmi)
	keymaps.clear()

	# Remove menu item
	bpy.types.TOPBAR_MT_render.remove(render_proxy_menu_item)

	# Deregister classes
	for cls in reversed(classes):
		bpy.utils.unregister_class(cls)
