#!/usr/bin/env python3
"""Rebuild a clean anatomical skeleton layout without altering character mesh geometry."""
import bpy, json, pathlib, sys
from mathutils import Vector

args=sys.argv[sys.argv.index("--")+1:]
if len(args)!=3: raise SystemExit("Usage: -- input.glb output.glb report.json")
src,dst,report_path=map(pathlib.Path,args)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=str(src))
scene=bpy.context.scene
meshes=[o for o in scene.objects if o.type=="MESH" and o.name!="Icosphere" and not o.name.startswith("QA_")]
if not meshes: raise RuntimeError("No character mesh found after excluding helper objects")
# Keep only the actual character mesh(es); remove stray imported helper geometry from this candidate copy.
for obj in list(scene.objects):
    if obj.type=="MESH" and obj not in meshes:
        bpy.data.objects.remove(obj,do_unlink=True)
mesh_verts=sum(len(o.data.vertices) for o in meshes)
mesh_tris=sum(sum(max(0,len(p.vertices)-2) for p in o.data.polygons) for o in meshes)
world_corners=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
lo=Vector(tuple(min(v[i] for v in world_corners) for i in range(3)))
hi=Vector(tuple(max(v[i] for v in world_corners) for i in range(3)))
dim=hi-lo
if dim.z < 0.5 or dim.x < 0.1: raise RuntimeError("Unexpected character bounds; refusing to place bones")
cx=(lo.x+hi.x)*0.5
cy=(lo.y+hi.y)*0.5
H=dim.z
# Anatomical landmarks are proportional to the inspected front/profile views.
def P(x,z,y=0.0):
    return Vector((cx+x*dim.x, cy+y*dim.y, lo.z+z*H))
# Build a fresh armature; retain the mesh objects and their vertex data exactly.
for obj in list(scene.objects):
    if obj.type=="ARMATURE":
        bpy.data.objects.remove(obj,do_unlink=True)
data=bpy.data.armatures.new("ShadowStar_Anatomical_Rig")
rig=bpy.data.objects.new("ShadowStar_Anatomical_Rig",data)
scene.collection.objects.link(rig)
rig.show_in_front=True
data.display_type="STICK"  # thin stick bones avoid oversized octahedral joint bulbs
bpy.context.view_layer.objects.active=rig
rig.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
eb=data.edit_bones
bones={}
def add(name,head,tail,parent=None,connect=False):
    b=eb.new(name); b.head=head; b.tail=tail
    if parent: b.parent=bones[parent]
    b.use_connect=connect
    bones[name]=b
# Landmark fractions measured against the actual mesh bounds.
pelvis=P(0.0,0.535)
spine0=P(0.0,0.535); spine1=P(0.0,0.665)
chest0=P(0.0,0.665); chest1=P(0.0,0.765)
neck0=P(0.0,0.765); neck1=P(0.0,0.825)
head0=P(0.0,0.825); head1=P(0.0,0.955)
add("root",P(0.0,0.49),pelvis)
add("pelvis",P(-0.145,0.535),P(0.145,0.535),"root")
add("spine",spine0,spine1,"pelvis")
add("chest",chest0,chest1,"spine",True)
add("neck",neck0,neck1,"chest",True)
add("head",head0,head1,"neck",True)
for side,sign in (("L",-1.0),("R",1.0)):
    hip=P(sign*0.145,0.535)
    knee=P(sign*0.145,0.285)
    ankle=P(sign*0.145,0.075)
    toe=P(sign*0.145,0.025,-0.30)
    add("thigh."+side,hip,knee,"pelvis")
    add("shin."+side,knee,ankle,"thigh."+side,True)
    add("foot."+side,ankle,toe,"shin."+side,True)
    shoulder=P(sign*0.225,0.755)
    elbow=P(sign*0.365,0.615)
    wrist=P(sign*0.475,0.485)
    hand=P(sign*0.495,0.455)
    add("clavicle."+side,P(0.0,0.755),shoulder,"chest")
    add("upper_arm."+side,shoulder,elbow,"clavicle."+side,True)
    add("forearm."+side,elbow,wrist,"upper_arm."+side,True)
    add("hand."+side,wrist,hand,"forearm."+side,True)
bpy.ops.object.mode_set(mode="OBJECT")
# Slim bone display widths; stick display keeps the knee and other joints visually unobtrusive; no sphere/circle proxy objects.
for b in data.bones:
    b.bbone_x=H*0.004
    b.bbone_z=H*0.004
    b.bbone_segments=1
# Do not leave an old armature modifier referencing the discarded rig.
for obj in meshes:
    for mod in list(obj.modifiers):
        if mod.type=="ARMATURE":
            obj.modifiers.remove(mod)
# Export only original character mesh(es) plus the rebuilt armature.
bpy.ops.object.select_all(action="DESELECT")
for obj in meshes+[rig]: obj.select_set(True)
bpy.context.view_layer.objects.active=rig
bpy.ops.export_scene.gltf(filepath=str(dst),export_format="GLB",use_selection=True)
report={
 "schema_version":1,"operation":"rig_layout_rebuild","status":"structural_layout_candidate_requires_visual_review",
 "mesh_objects":len(meshes),"vertices_before":mesh_verts,
 "vertices_after":sum(len(o.data.vertices) for o in meshes),
 "triangles_before":mesh_tris,
 "triangles_after":sum(sum(max(0,len(p.vertices)-2) for p in o.data.polygons) for o in meshes),
 "mesh_bounds_world_min":list(lo),"mesh_bounds_world_max":list(hi),
 "armature":"ShadowStar_Anatomical_Rig",
 "bone_count":len(data.bones),
 "bones":[{"name":b.name,"head":list(rig.matrix_world @ b.head_local),"tail":list(rig.matrix_world @ b.tail_local),"parent":b.parent.name if b.parent else None} for b in data.bones],
 "weights_created":False,"deformation_tested":False,"source_mesh_geometry_preserved":True,
 "candidate_glb":dst.name
}
pathlib.Path(report_path).write_text(json.dumps(report,indent=2))
print("CF_RIG_LAYOUT="+json.dumps({"bones":len(data.bones),"vertices":report["vertices_after"],"triangles":report["triangles_after"]}))
