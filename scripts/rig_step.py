#!/usr/bin/env python3
"""Add exactly one anatomical bone to a GLB, render a multi-angle QA set, and export."""
import bpy, json, math, pathlib, sys
from mathutils import Vector, Matrix
args=sys.argv[sys.argv.index("--")+1:]
if len(args)!=3: raise SystemExit("Usage: -- input.glb output.glb report.json")
src,dst,report_path=map(pathlib.Path,args)
p=json.loads(pathlib.Path(sys.argv[sys.argv.index("--")+1] if False else args[0]).read_text()) if False else None
# Parameters are supplied as a JSON file via CF_BONE_PARAMS.
params=json.loads(pathlib.Path(__import__("os").environ["CF_BONE_PARAMS"]).read_text())
bone=params["bone"]
action=str(bone.get("action", "add")).lower()
if action not in ("add", "adjust"):
    raise ValueError("bone.action must be add or adjust")
name=str(bone["name"])
# Requests use glTF's Y-up coordinates; Blender scenes are Z-up after import.
def gltf_to_blender(v):
    return Vector((v[0], -v[2], v[1]))
head=gltf_to_blender(bone["head"]) if "head" in bone else None
tail=gltf_to_blender(bone["tail"]) if "tail" in bone else None
if action == "add" and (head is None or tail is None): raise ValueError("Adding a bone requires head and tail")
if head is not None and tail is not None and (tail-head).length < 1e-5: raise ValueError("Bone head and tail are too close")
requested_width=bone.get("width")
parent=bone.get("parent")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
if not meshes: raise RuntimeError("No mesh imported")
verts=sum(len(o.data.vertices) for o in meshes)
tris=sum(sum(max(0,len(poly.vertices)-2) for poly in o.data.polygons) for o in meshes)
# Derive a conservative default display radius from the actual character height.
# Explicit per-bone widths remain possible, but every result records its scale ratio.
world_corners=[o.matrix_world @ Vector(corner) for o in meshes for corner in o.bound_box]
bounds_min=Vector(tuple(min(v[i] for v in world_corners) for i in range(3)))
bounds_max=Vector(tuple(max(v[i] for v in world_corners) for i in range(3)))
model_dimensions=bounds_max-bounds_min
model_height=max(model_dimensions.z,1e-6)
width=float(requested_width if requested_width is not None else model_height*0.003)
if not 0.0005 <= width <= 0.06: raise ValueError("Bone width outside safe range 0.0005..0.06")
arms=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
if len(arms)>1: raise RuntimeError("Expected at most one armature")
if arms: arm=arms[0]
else:
    data=bpy.data.armatures.new("CharacterFoundry_Rig")
    arm=bpy.data.objects.new("CharacterFoundry_Rig",data)
    bpy.context.collection.objects.link(arm)
    arm.show_in_front=True
    arm.data.display_type="BBONE"
if action == "add" and name in arm.data.bones: raise RuntimeError("Bone already exists: "+name)
if action == "adjust" and name not in arm.data.bones: raise RuntimeError("Cannot adjust missing bone: "+name)
bpy.context.view_layer.objects.active=arm
arm.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
if action == "add":
    eb=arm.data.edit_bones.new(name)
    eb.head=head; eb.tail=tail
else:
    eb=arm.data.edit_bones[name]
    if "head" in bone: eb.head=head
    if "tail" in bone: eb.tail=tail
if "parent" in bone:
    if parent is not None and parent not in arm.data.edit_bones: raise RuntimeError("Parent bone not found: "+str(parent))
    eb.parent=arm.data.edit_bones.get(parent) if parent else None
    eb.use_connect=bool(bone.get("use_connect",False))
for child_name in bone.get("reparent_children", []):
    if child_name not in arm.data.edit_bones: raise RuntimeError("Child bone to reparent not found: "+child_name)
    child=arm.data.edit_bones[child_name]
    child.parent=eb
    child.use_connect=bool(bone.get("connect_reparented_children", True))
if "roll" in bone or action == "add":
    eb.roll=float(bone.get("roll",0.0))
bpy.ops.object.mode_set(mode="OBJECT")
db=arm.data.bones[name]
head=db.head_local.copy(); tail=db.tail_local.copy()
if "width" in bone or action == "add":
    db.bbone_x=width; db.bbone_z=width
if "segments" in bone or action == "add":
    db.bbone_segments=max(1,min(8,int(bone.get("segments",3))))
arm.data.display_type="BBONE"
# Keep the imported mesh unchanged; this step creates a structural bone only.
if verts != sum(len(o.data.vertices) for o in meshes): raise RuntimeError("Vertex count changed unexpectedly")
# Render-only proxy geometry: Blender armature objects do not appear in offline renders.
# Excluded from GLB export; these proxies make bone size inspectable in PNG renders.
width=max(float(db.bbone_x),float(db.bbone_z))
direction=tail-head
mid=(head+tail)*0.5
bpy.ops.mesh.primitive_cone_add(vertices=20, radius1=width, radius2=width*0.78, depth=direction.length, location=mid)
proxy=bpy.context.object; proxy.name="QA_BONE_"+name
proxy.rotation_euler=direction.to_track_quat("Z","Y").to_euler()
proxy_mat=bpy.data.materials.new("QA_Bone_Material"); proxy_mat.diffuse_color=(0.95,0.22,0.055,1); proxy_mat.use_nodes=True
bsdf=proxy_mat.node_tree.nodes.get("Principled BSDF")
if bsdf: bsdf.inputs["Base Color"].default_value=(0.95,0.12,0.025,1); bsdf.inputs["Roughness"].default_value=0.62
proxy.data.materials.append(proxy_mat)
for label,point in (("HEAD",head),("TAIL",tail)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=width*1.12, location=point)
    marker=bpy.context.object; marker.name="QA_"+label+"_"+name; marker.data.materials.append(proxy_mat)
# Render setup
scene=bpy.context.scene
scene.render.engine="BLENDER_EEVEE_NEXT"
scene.eevee.taa_render_samples=16
scene.render.resolution_x=900; scene.render.resolution_y=900; scene.render.resolution_percentage=65
scene.render.image_settings.file_format="PNG"
scene.render.film_transparent=False
if scene.world is None:
    scene.world=bpy.data.worlds.new("CF_QA_World")
scene.world.color=(0.08,0.08,0.08)
# Ghost the mesh only for QA renders so the internal bone can be inspected.
# Restore every original material before GLB export.
original_materials={o.name:[slot.material for slot in o.material_slots] for o in meshes}
qa_mesh_mat=bpy.data.materials.new("QA_Ghost_Mesh_Material")
qa_mesh_mat.diffuse_color=(0.82,0.84,0.88,0.32)
qa_mesh_mat.use_nodes=True
qa_bsdf=qa_mesh_mat.node_tree.nodes.get("Principled BSDF")
if qa_bsdf:
    qa_bsdf.inputs["Base Color"].default_value=(0.82,0.84,0.88,1)
    qa_bsdf.inputs["Alpha"].default_value=0.32
    qa_bsdf.inputs["Roughness"].default_value=0.9
qa_mesh_mat.surface_render_method="BLENDED"
for o in meshes:
    o.data.materials.clear()
    o.data.materials.append(qa_mesh_mat)
# camera/light
def aim(obj,point):
    forward=(Vector(point)-obj.location).normalized()
    world_up=Vector((0,0,1))
    if abs(forward.dot(world_up)) > 0.98:
        world_up=Vector((0,1,0))
    right=forward.cross(world_up).normalized()
    up=right.cross(forward).normalized()
    rotation=Matrix((right,up,-forward)).transposed()
    obj.rotation_euler=rotation.to_euler()
cam_data=bpy.data.cameras.new("CF_QA_Camera"); cam=bpy.data.objects.new("CF_QA_Camera",cam_data); scene.collection.objects.link(cam); scene.camera=cam
light_data=bpy.data.lights.new("CF_Key","AREA"); light=bpy.data.objects.new("CF_Key",light_data); scene.collection.objects.link(light); light_data.energy=1800; light_data.shape="DISK"; light_data.size=5
# Bounding sphere of model; Blender is Z-up.
world_pts=[o.matrix_world @ Vector(corner) for o in meshes for corner in o.bound_box]
center=sum(world_pts,Vector())/len(world_pts)
radius=max((v-center).length for v in world_pts)*2.6
outdir=dst.parent/"views"; outdir.mkdir(parents=True,exist_ok=True)
views=[]
for elev in (0,30,-30,60,-60,90,-90):
    azimuths=(0,) if abs(elev)==90 else range(0,360,45)
    for az in azimuths:
        er=math.radians(elev); ar=math.radians(az)
        direction=Vector((math.cos(er)*math.sin(ar), math.cos(er)*math.cos(ar), math.sin(er)))
        cam.location=center+direction*radius; aim(cam,center)
        light.location=center+Vector((radius*0.4,radius*0.5,radius*0.8)); aim(light,center)
        cam_data.lens=52
        filename=f"view_e{elev:+03d}_a{az:03d}.png"
        scene.render.filepath=str(outdir/filename)
        bpy.ops.render.render(write_still=True)
        views.append({"file":filename,"azimuth":az,"elevation":elev})
# Restore the source materials exactly before exporting.
for o in meshes:
    o.data.materials.clear()
    for material in original_materials[o.name]:
        o.data.materials.append(material)
# Export with armature and unchanged mesh topology
bpy.ops.object.select_all(action="DESELECT")
for o in meshes+[arm]: o.select_set(True)
bpy.context.view_layer.objects.active=arm
bpy.ops.export_scene.gltf(filepath=str(dst),export_format="GLB",use_selection=True)
report={"schema_version":1,"action":action,"bone_changed":name,"head":list(head),"tail":list(tail),"parent":parent,"roll":float(bone.get("roll",0.0)),"display_width":width,"width_to_model_height":width/model_height,"model_dimensions_blender":[float(v) for v in model_dimensions],"bbone_segments":db.bbone_segments,"vertices_before":verts,"vertices_after":sum(len(o.data.vertices) for o in meshes),"triangles_before":tris,"triangles_after":sum(sum(max(0,len(poly.vertices)-2) for poly in o.data.polygons) for o in meshes),"armature_bones":[b.name for b in arm.data.bones],"bone_hierarchy":[{"name":b.name,"parent":b.parent.name if b.parent else None} for b in arm.data.bones],"reparented_children":list(bone.get("reparent_children", [])),"views":views,"candidate_glb":dst.name,"status":"candidate_requires_visual_review"}
pathlib.Path(report_path).write_text(json.dumps(report,indent=2))
print("CF_RIG_STEP="+json.dumps({"action":action,"bone":name,"views":len(views),"vertices":report["vertices_after"],"triangles":report["triangles_after"]}))
