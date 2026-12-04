#!/usr/bin/env python3
import bpy,bmesh,json,pathlib,sys
args=sys.argv[sys.argv.index("--")+1:]
if len(args)!=2:raise SystemExit("Usage: -- input.glb output.json")
src,dst=pathlib.Path(args[0]),pathlib.Path(args[1])
bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.gltf(filepath=str(src))
meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]; rigs=[o for o in bpy.context.scene.objects if o.type=="ARMATURE"]
tot={"vertices":0,"polygons":0,"triangles":0,"boundary_edges":0,"non_manifold_edges":0,"degenerate_faces":0}; rows=[]; mats=set()
for o in meshes:
 m=o.data; bm=bmesh.new();bm.from_mesh(m);bm.normal_update()
 boundary=sum(e.is_boundary for e in bm.edges); nonman=sum(not e.is_manifold for e in bm.edges); deg=sum(f.calc_area()<=1e-12 for f in bm.faces);bm.free()
 tri=sum(max(0,len(p.vertices)-2) for p in m.polygons)
 row={"object":o.name,"vertices":len(m.vertices),"polygons":len(m.polygons),"triangles":tri,"dimensions":[round(float(v),6) for v in o.dimensions],"uv_layers":[u.name for u in m.uv_layers],"materials":[s.material.name if s.material else None for s in o.material_slots],"boundary_edges":boundary,"non_manifold_edges":nonman,"degenerate_faces":deg}
 rows.append(row)
 for k in tot:tot[k]+=row.get(k,0)
 for s in o.material_slots:
  if s.material:mats.add(s.material.name)
report={"schema_version":1,"source_file":src.name,"blender_version":bpy.app.version_string,"mesh_object_count":len(meshes),"armature_count":len(rigs),"armature_bones":[{"armature":o.name,"bone_count":len(o.data.bones),"bones":[b.name for b in o.data.bones]} for o in rigs],"animation_actions":[{"name":a.name,"frame_range":[float(a.frame_range[0]),float(a.frame_range[1])]} for a in bpy.data.actions],"material_names":sorted(mats),"totals":tot,"meshes":rows,"notes":["Read-only import; source was not modified.","Diagnostics do not certify animation readiness or engine compatibility."]}
dst.write_text(json.dumps(report,indent=2));print("CF_GLB_INSPECTION="+json.dumps({"mesh_objects":len(meshes),"vertices":tot["vertices"],"triangles":tot["triangles"],"armatures":len(rigs)}))
