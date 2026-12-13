import bpy, math, sys
from pathlib import Path
from mathutils import Vector

base = Path.cwd() / "examples/workshop"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 12
scene.cycles.use_denoising = True
scene.render.resolution_x = 1400
scene.render.resolution_y = 850
scene.render.resolution_percentage = 100
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (0.6, 0.6, 0.6)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def mat(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*colour, 1)
    return m


navy = mat("Carbon", (0.032, 0.061, 0.092))
white = mat("Bone", (0.86, 0.83, 0.74))
teal = mat("Lagoon", (0.02, 0.45, 0.43))
gold = mat("Amber", (0.99, 0.37, 0.05))
mid = mat("Stone", (0.46, 0.54, 0.62))


def part(f, m, x, y, angle=0, scale=1, centre=True):
    bpy.ops.wm.stl_import(filepath=str(base / (f + ".stl")))
    ob = bpy.context.object
    ob.data.materials.append(m)
    if centre:
        bounds = [Vector(v) for v in ob.bound_box]
        c = sum(bounds, Vector()) / 8
        c.z = min(b.z for b in bounds)
        for v in ob.data.vertices:
            v.co -= c
    ob.scale = [scale] * 3
    ob.rotation_euler.z = math.radians(angle)
    ob.location.x = x
    ob.location.y = y
    return ob


if "--samples" in sys.argv:
    part("support/ledge",teal,-47,14)
    part("slide/rail",gold,-16,16)
    for i in range(3):
        part(f"slide/jaw-{15+i*10}",navy if i!=1 else teal,8+21*i,16)
        part(f"hooks/hook-{4+i*2}",teal if i==1 else navy,-53+18*i,-17)
        part(f"snap/catch-{i+1}",navy if i!=1 else teal,12+16*i,-24)
    part("snap/arm",gold,27,-10)
else:
    part("fit/fit", teal, -33, 27, scale=1.3)
    part("verified-colour/backing", navy, 33, 29)
    part("verified-colour/artwork", white, 33, 29, centre=False).location = (3, 19, 5)
    part("snap/arm", gold, -45, 5, scale=1.25)
    for i in range(3):
        part("snap/catch-" + str(i + 1), teal if i == 1 else navy, -55 + i * 17, -13, scale=1.15)
    part("thread/screw", gold, -49, -32, scale=1.35)
    for i in range(3):
        part("thread/nut-" + str(i + 1), teal if i == 1 else navy, -33 + i * 15, -32, scale=1.03)
    part("hinge/inner", teal, 30, -27, centre=False)
    part("hinge/outer", navy, 30, -27, centre=False)
    part("hinge/pin", gold, 30, -27, centre=False).location.z = 1
    part("trace/traced", mid, 30, 3, scale=0.59)
bpy.ops.mesh.primitive_plane_add(size=600)
bpy.context.object.data.materials.append(mat("Ground", (0.73, 0.76, 0.77)))
bpy.ops.object.light_add(type="AREA", location=(-35, -35, 140))
light = bpy.context.object
light.data.energy = 230000
light.data.shape = "DISK"
light.data.size = 100
bpy.ops.object.camera_add(location=(28, -135, 210))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, 0, 3)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "ORTHO"
cam.data.ortho_scale = 163
cam.data.clip_end = 500
scene.camera = cam
scene.render.filepath = str(base / ("samples.png" if "--samples" in sys.argv else "workshop.png"))
bpy.ops.render.render(write_still=True)
