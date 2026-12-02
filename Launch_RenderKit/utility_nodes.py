import bpy

###########################################################################
# Compositing node group access
# •Blender 5.2: a single scene compositing node group (Scene.compositing_node_group)
# •Blender 5.3+: any number of compositor effects, each with its own node group
#   (Scene.compositing_node_group is deprecated and only returns the active effect)

def get_compositing_groups(scene):
	"""Return every unique node group that takes part in final rendering."""
	groups = []
	
	effects = getattr(scene, 'compositor_effects', None)
	if effects is not None:
		for effect in effects:
			group = effect.node_group
			if effect.enable_for_render and group and group not in groups:
				groups.append(group)
		return groups
	
	group = scene.compositing_node_group
	if group:
		groups.append(group)
	return groups

def get_file_output_nodes(scene):
	"""Return (group, node) pairs for every unmuted File Output node used when rendering."""
	return [
		(group, node)
		for group in get_compositing_groups(scene)
		for node in group.nodes
		if isinstance(node, bpy.types.CompositorNodeOutputFile) and not node.mute
	]

###########################################################################
# File Output node variable handling
# Stored data layout: {node group name: {node name: {"directory", "file_name", "outputs": {item identifier: {"name"}}}}}
# Items are matched by the identifier of their socket, which stays the same when other items are added or removed (or the item is renamed)

def _item_pairs(node):
	"""Return (identifier, item) pairs for every File Output item of a node."""
	items = list(node.file_output_items)
	identifiers = [socket.identifier for socket in node.inputs if socket.identifier != '__extend__']
	# Sockets and items should always line up; fall back to the position if they ever don't
	if len(identifiers) != len(items):
		identifiers = [str(index) for index in range(len(items))]
	return list(zip(identifiers, items))

def store_file_output_nodes(scene):
	"""Capture the original File Output values. Returns (stored data, True if {serial} is used)."""
	stored = {}
	serial_used = False
	for group, node in get_file_output_nodes(scene):
		outputs = {identifier: {"name": item.name} for identifier, item in _item_pairs(node)}
		stored.setdefault(group.name, {})[node.name] = {
			"directory": node.directory,
			"file_name": node.file_name,
			"outputs": outputs,
		}
		if '{serial}' in node.directory or '{serial}' in node.file_name or any('{serial}' in data["name"] for data in outputs.values()):
			serial_used = True
	return stored, serial_used

def _stored_nodes(stored):
	for group_name, nodes in stored.items():
		group = bpy.data.node_groups.get(group_name)
		if group is None:
			continue
		for node_name, node_data in nodes.items():
			node = group.nodes.get(node_name)
			if isinstance(node, bpy.types.CompositorNodeOutputFile) and not node.mute:
				yield node, node_data

def apply_file_output_variables(stored, replace):
	"""Resolve variables from the stored originals, writing only values that changed."""
	for node, node_data in _stored_nodes(stored):
		directory = replace(node_data.get("directory", node.directory))
		if node.directory != directory:
			node.directory = directory
		file_name = replace(node_data.get("file_name", node.file_name))
		if node.file_name != file_name:
			node.file_name = file_name
		outputs = node_data.get("outputs", {})
		for identifier, item in _item_pairs(node):
			port_data = outputs.get(identifier)
			if port_data is None:
				continue
			name = replace(port_data.get("name", item.name))
			if item.name != name:
				item.name = name

def restore_file_output_nodes(stored):
	"""Put the original unprocessed values back."""
	for node, node_data in _stored_nodes(stored):
		node.directory = node_data.get("directory", node.directory)
		node.file_name = node_data.get("file_name", node.file_name)
		outputs = node_data.get("outputs", {})
		for identifier, item in _item_pairs(node):
			port_data = outputs.get(identifier)
			if port_data is not None:
				item.name = port_data.get("name", item.name)

###########################################################################
# Material node access

def get_material_node(material_name, node_name):
	"""Return a node from a named material, or None if the material, node tree, or node is missing."""
	material = bpy.data.materials.get(material_name)
	if material is None or material.node_tree is None:
		return None
	return material.node_tree.nodes.get(node_name)

def get_active_material(obj):
	"""Return the active material of an object, or None if there is no object or material."""
	return obj.active_material if obj else None

def get_active_material_node(obj):
	"""Return the active node of an object's active material, or None."""
	material = get_active_material(obj)
	if material is None or material.node_tree is None:
		return None
	return material.node_tree.nodes.active
