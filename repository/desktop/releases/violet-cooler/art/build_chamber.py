from pathlib import Path
from math import cos, sin, pi, radians
import struct
import sys
import bpy
from mathutils import Vector


OUT = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.name = "Violet • aperture housing"
scene.render.engine = "CYCLES"
scene.cycles.samples = 28
scene.cycles.use_denoising = True
scene.cycles.device = "CPU"
scene.render.threads_mode = "FIXED"
scene.render.threads = 6
scene.render.resolution_x = 480
scene.render.resolution_y = 480
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.view_settings.view_transform = "Standard"
scene.render.film_transparent = False
for option in ("date", "time", "render_time", "frame", "frame_range", "memory", "hostname", "camera", "lens", "scene", "marker", "filename", "sequencer_strip", "note"):
    attr = f"use_stamp_{option}"
    if hasattr(scene.render, attr):
        setattr(scene.render, attr, False)
scene.world = bpy.data.worlds.new("Studio bounce")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.25,.20,.32,1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = .35


def group(name):
    layer = bpy.data.collections.new(name)
    scene.collection.children.link(layer)
    return layer


body = group("01   /   Shell & inlaid panels")
halo = group("02   /   Milled aperture")
optics = group("03   /   Ceramic iris & lens")
etch = group("04   /   Etching & perimeter vents")
rig = group("05   /   Orthographic studio")


def color(hex_value):
    rgb = [int(hex_value[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in rgb) + (1,)


def material(name, base, metal, roughness, glow=0, texture=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color(base)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Emission Color"].default_value = color(base)
    bsdf.inputs["Emission Strength"].default_value = glow
    mat.diffuse_color = color(base)
    if texture:
        nodes = mat.node_tree.nodes
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 170
        noise.inputs["Detail"].default_value = 2
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .13
        bump.inputs["Distance"].default_value = .0009
        mat.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        mat.node_tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


shell = material("Powder-coated • graphite plum","231e30",.42,.49,.11,True)
skin = material("Armour • black violet","312940",.54,.37,.11,True)
lip = material("Milled edges • muted lavender","4c405e",.72,.29,.07)
well = material("Recess • blackcurrant","1e182b",.32,.55,.16)
ring = material("Aperture • satin titanium","44364f",.65,.34,.11,True)
iris = [material(f"Iris ceramic • {i+1}",c,.55,.36,.13) for i,c in enumerate(("352843","30253e","392c47"))]
groove = material("Cuts • deep aubergine","120e1c",.20,.67,.10)
signal = material("Inlaid enamel • mulberry","694578",.54,.32,.25)
edge = material("Etched indices • mauve steel","55445e",.52,.40,.15)
glass = material("Lens • smoked amethyst","31213e",.61,.24,.19)


def xyz(x, y, z):
    return ((x-240)/100, (240-y)/100, z/100)


def mesh(name, verts, faces, mat, parent, bevel=0):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    parent.objects.link(obj)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Machined radius", "BEVEL")
        mod.width = bevel/100
        mod.segments = 3
        mod = obj.modifiers.new("Planar normals", "WEIGHTED_NORMAL")
    return obj


def panel(name, pts, z, depth, mat, parent=body, bevel=.6):
    # XY image coordinates run downwards. Top vertices wind counter-clockwise in world space.
    area = sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(pts,pts[1:]+pts[:1]))
    if area > 0:
        pts = list(reversed(pts))
    n = len(pts)
    verts = [xyz(x,y,h) for h in (z-depth,z) for x,y in pts]
    faces = [tuple(reversed(range(n))), tuple(range(n,2*n))]
    faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return mesh(name,verts,faces,mat,parent,bevel)


CX, CY = 240, 227
def polar(r, deg):
    a = radians(deg)
    return CX+r*cos(a), CY+r*sin(a)


def arc(name, outer, inner, start, end, z, depth, mat, parent=halo, bevel=.3):
    # Quads run continuously around each band, retaining truly open gaps between segments.
    n = max(3, round((end-start)/2.5))
    verts = []
    for i in range(n+1):
        a = start + (end-start)*i/n
        for r,h in ((outer,z),(inner,z),(outer,z-depth),(inner,z-depth)):
            verts.append(xyz(*polar(r,a),h))
    faces = []
    for i in range(n):
        j = 4*i
        faces.extend([(j,j+1,j+5,j+4),(j+2,j+6,j+7,j+3),
                      (j,j+4,j+6,j+2),(j+1,j+3,j+7,j+5)])
    faces.extend([(0,2,3,1),(4*n,4*n+1,4*n+3,4*n+2)])
    return mesh(name,verts,faces,mat,parent,bevel)


def rect(name,x,y,w,h,z,mat,parent=etch,corner=0):
    k=min(corner,w/2,h/2)
    pts=[(x+k,y),(x+w,y),(x+w,y+h-k),(x+w-k,y+h),(x,y+h),(x,y+k)] if k else [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
    return panel(name,pts,z,.8,mat,parent,.18)


panel("Continuous back shell",[(-18,-18),(498,-18),(498,498),(-18,498)],0,4,shell)
# Opposing armour panels create long diagonal seams in the empty side columns.
patterns = [
    [(-5,43),(101,43),(162,103),(158,133),(113,174),(82,198),(-5,198)],
    [(-5,204),(77,204),(109,186),(126,205),(122,274),(84,314),(-5,314)],
    [(-5,320),(84,320),(123,280),(145,289),(177,323),(151,350),(123,364),(-5,364)],
    [(-5,370),(120,370),(147,359),(174,354),(192,376),(192,485),(-5,485)]
]
for side in (0,1):
    for i, points in enumerate(patterns):
        points = [(480-x,y) for x,y in points] if side else points
        panel(f"Shell flank {side+1} / {i+1}", points, 1.8, 1.7, skin, bevel=1.25)

# Recessed circular instrument seat, a double inlaid outside rim and a tiered inner lip.
arc("Outer shadow gasket",132,100,0,360,3.4,3,groove)
arc("Flanged outer housing",130,109,0,360,5.4,3.7,ring,bevel=1.25)
arc("Rolled outer bevel",131.1,129.5,0,360,5.55,1.3,lip)
arc("Hairline outer engraving",127.5,126.3,0,360,5.48,.7,groove)
arc("Stepped inner gasket",111.8,99.0,0,360,4.2,2.5,well,bevel=.7)
arc("Inner optical ring",103,98.2,0,360,5.1,2.7,lip,bevel=.7)
arc("Lens shadow line",98.9,96.1,0,360,3.4,2.2,groove)
for i in range(8):
    a = i*45 + 6
    arc(f"Retainer segment {i+1:02}",122.8,115.1,a,a+39,6.1,1.6,skin,bevel=.45)
    arc(f"Fine enamel insert {i+1:02}",123.9,122.45,a+3,a+22,6.0,.7,signal)
    for j in range(4):
        pos = a+26+j*2.3
        arc(f"Index {i+1}.{j+1}",125.4,122.8 if j == 0 else 124.0,pos,pos+.56,5.65,.5,edge,bevel=0)

panel("Deep aperture bed",[polar(98,i*3) for i in range(120)],1.9,1.5,well,optics)
# Swept facets, each separate so the iris remains editable.
for i in range(12):
    a = i * 30
    pts = [polar(96.7,a+j*3) for j in range(10)]
    pts += [polar(69,a+41),polar(34,a+68),polar(30,a+63),polar(59,a+27)]
    panel(f"Iris vane {i+1:02}",pts,2.9,.8,iris[i%3],optics,.4)
panel("Smoked center window",[polar(39,i*5) for i in range(72)],3.25,.8,glass,optics,.4)
arc("Center glass retaining edge",41,39,0,360,3.5,.8,ring,optics)

# Three diagonal louvers in each exposed lower wing with an adjacent riveted cap.
for side in (0,1):
    flip = (lambda x: 480-x) if side else (lambda x: x)
    for i in range(5):
        x=28+i*8.5
        pts=[(flip(x),344),(flip(x+11),333),(flip(x+15),333),(flip(x+4),344)]
        panel(f"Louver well {side+1}.{i+1}",pts,2.15,.6,groove,etch,.5)
        pts=[(flip(x+.5),344.3),(flip(x+4.5),344.3),(flip(x+14.9),333.8),(flip(x+14.9),334.7),(flip(x+4.5),345.1),(flip(x+.5),345.1)]
        panel(f"Louver sill {side+1}.{i+1}",pts,2.2,.5,lip,etch,.1)
    for y in (57,294,353):
        x=18 if side==0 else 462
        pts=[(x+2.4*cos(k*pi/3),y+2.4*sin(k*pi/3)) for k in range(6)]
        panel(f"Flush hex fixing {side+1}.{y}",pts,2.35,.5,lip,etch,.22)
        rect("Slotted head",x-1.4,y-.36,2.8,.72,2.52,groove)


def aim(obj, at):
    obj.rotation_euler=(Vector(at)-obj.location).to_track_quat("-Z","Y").to_euler()


def softbox(name, location, target, power, size, tint):
    data=bpy.data.lights.new(name,"AREA")
    data.shape="DISK"
    data.size=size
    data.energy=power
    data.color=tint
    obj=bpy.data.objects.new(name,data)
    rig.objects.link(obj)
    obj.location=location
    aim(obj,target)


softbox("Upper-left ribbon",(-3.8,3.9,3.5),(0,0,0),185,3.5,(.84,.78,1))
softbox("Amethyst rim",(2.3,-1.5,2),(.25,0,0),68,2.8,(.69,.41,1))
softbox("Wide frontal fill",(0,0,4.9),(0,0,0),44,4.8,(.86,.83,1))
cam=bpy.data.cameras.new("480 square • face-on")
cam.type="ORTHO"
cam.ortho_scale=4.8
camera=bpy.data.objects.new("Cooler face",cam)
rig.objects.link(camera)
camera.location=(0,0,8)
camera.rotation_euler=(0,0,0)
scene.camera=camera
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective="CAMERA"
            area.spaces.active.shading.color_type="MATERIAL"
            area.spaces.active.overlay.show_overlays=False
scene.render.filepath="//Violet-Aperture-Plate.png"
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "Violet-Aperture.blend"))
bpy.ops.render.render(write_still=True)

# Keep the encoded RGB samples, bit depth and dimensions. Blender also writes
# scene names, absolute paths, render times and EXIF into ancillary PNG chunks.
plate = OUT / "Violet-Aperture-Plate.png"
data = plate.read_bytes()
assert data[:8] == b"\x89PNG\r\n\x1a\n"
parts = [data[:8]]
offset = 8
while offset < len(data):
    length = struct.unpack_from(">I", data, offset)[0]
    end = offset + length + 12
    kind = data[offset+4:offset+8]
    if kind in (b"IHDR", b"IDAT", b"IEND"):
        parts.append(data[offset:end])
    offset = end
assert offset == len(data) and parts[-1][4:8] == b"IEND"
plate.write_bytes(b"".join(parts))
