import math
import os
import sys
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    output_path = os.path.abspath("output/render.png")
    samples = 96
    res_x = 1920
    res_y = 1080

    i = 0
    while i < len(argv):
        if argv[i] == "--output" and i + 1 < len(argv):
            output_path = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--samples" and i + 1 < len(argv):
            samples = int(argv[i + 1])
            i += 2
        elif argv[i] == "--width" and i + 1 < len(argv):
            res_x = int(argv[i + 1])
            i += 2
        elif argv[i] == "--height" and i + 1 < len(argv):
            res_y = int(argv[i + 1])
            i += 2
        else:
            i += 1

    return output_path, samples, res_x, res_y


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj):
    if obj.type != "MESH":
        return
    for poly in obj.data.polygons:
        poly.use_smooth = True


def make_emission_mat(name, color, strength):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    emit = nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1.0)
    emit.inputs["Strength"].default_value = strength
    links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_floor_mat():
    mat = bpy.data.materials.new(name="WetDarkFloor")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.018, 0.020, 0.028, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Coat Weight"].default_value = 0.45
    bsdf.inputs["Coat Roughness"].default_value = 0.06

    tex_coord = nodes.new("ShaderNodeTexCoord")

    noise_large = nodes.new("ShaderNodeTexNoise")
    noise_large.inputs["Scale"].default_value = 1.6
    noise_large.inputs["Detail"].default_value = 8.0
    noise_large.inputs["Roughness"].default_value = 0.55

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.30
    ramp.color_ramp.elements[0].color = (0.03, 0.03, 0.03, 1.0)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.24, 0.24, 0.24, 1.0)

    noise_fine = nodes.new("ShaderNodeTexNoise")
    noise_fine.inputs["Scale"].default_value = 18.0
    noise_fine.inputs["Detail"].default_value = 6.0

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.06
    bump.inputs["Distance"].default_value = 0.01

    links.new(tex_coord.outputs["Object"], noise_large.inputs["Vector"])
    links.new(noise_large.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])

    links.new(tex_coord.outputs["Object"], noise_fine.inputs["Vector"])
    links.new(noise_fine.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_metal_mat(name, base_color, metallic=1.0, roughness=0.14, coat=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    return mat


def make_crystal_mat():
    mat = bpy.data.materials.new(name="DarkObsidianCrystal")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.04, 0.06, 0.10, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Coat Weight"].default_value = 1.0
    bsdf.inputs["Coat Roughness"].default_value = 0.02
    return mat


def make_glass_orb_mat(name, tint):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.52
    bsdf.inputs["Transmission Weight"].default_value = 0.92
    bsdf.inputs["Coat Weight"].default_value = 0.5
    return mat


def add_bevel(obj, width=0.015, segments=3):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"


def point_at(obj, target):
    direction = Vector(target) - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def build_scene():
    # Materials
    floor_mat = make_floor_mat()
    dark_steel = make_metal_mat("DarkSteel", (0.035, 0.038, 0.048), metallic=0.92, roughness=0.26, coat=0.2)
    chrome_mat = make_metal_mat("BrushedChrome", (0.78, 0.82, 0.88), metallic=1.0, roughness=0.09, coat=0.3)
    rose_chrome = make_metal_mat("RoseMetal", (0.85, 0.55, 0.68), metallic=1.0, roughness=0.12, coat=0.2)
    core_mat = make_crystal_mat()
    glass_cyan = make_glass_orb_mat("GlassCyan", (0.75, 0.96, 1.0))

    neon_cyan = make_emission_mat("NeonCyan", (0.0, 0.88, 1.0), 18.0)
    neon_magenta = make_emission_mat("NeonMagenta", (1.0, 0.12, 0.48), 18.0)
    neon_violet = make_emission_mat("NeonViolet", (0.48, 0.16, 1.0), 12.0)
    neon_amber = make_emission_mat("NeonAmber", (1.0, 0.55, 0.12), 14.0)

    # Floor
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Floor"
    floor.data.materials.append(floor_mat)

    # Stepped circular pedestal
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=2.15, depth=0.14, location=(0.0, 0.0, 0.07))
    ped1 = bpy.context.active_object
    ped1.name = "PedestalBase"
    add_bevel(ped1, width=0.015, segments=3)
    set_smooth(ped1)
    ped1.data.materials.append(dark_steel)

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=1.55, depth=0.14, location=(0.0, 0.0, 0.21))
    ped2 = bpy.context.active_object
    ped2.name = "PedestalTop"
    add_bevel(ped2, width=0.012, segments=3)
    set_smooth(ped2)
    ped2.data.materials.append(dark_steel)

    # Pedestal neon ring trims
    bpy.ops.mesh.primitive_torus_add(
        major_radius=2.16,
        minor_radius=0.014,
        major_segments=96,
        minor_segments=20,
        location=(0.0, 0.0, 0.13),
    )
    trim1 = bpy.context.active_object
    trim1.name = "PedestalNeonOuter"
    set_smooth(trim1)
    trim1.data.materials.append(neon_cyan)

    bpy.ops.mesh.primitive_torus_add(
        major_radius=1.56,
        minor_radius=0.012,
        major_segments=96,
        minor_segments=20,
        location=(0.0, 0.0, 0.27),
    )
    trim2 = bpy.context.active_object
    trim2.name = "PedestalNeonInner"
    set_smooth(trim2)
    trim2.data.materials.append(neon_magenta)

    # Floating centerpiece coordinates
    center = (0.0, 0.0, 1.72)

    # Core faceted obsidian icosphere (flat shaded + bevel for crisp highlights)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.46, location=center)
    core = bpy.context.active_object
    core.name = "ObsidianCore"
    core.rotation_euler = (math.radians(18), math.radians(24), math.radians(12))
    add_bevel(core, width=0.012, segments=2)
    core.data.materials.append(core_mat)

    # Inner glowing wireframe-like cage (dual thin neon rings closely hugging core)
    for idx, (rot, mat) in enumerate(
        [
            ((math.radians(48), math.radians(20), math.radians(10)), neon_cyan),
            ((math.radians(-52), math.radians(35), math.radians(-20)), neon_magenta),
        ]
    ):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.68,
            minor_radius=0.016,
            major_segments=96,
            minor_segments=24,
            location=center,
            rotation=rot,
        )
        r = bpy.context.active_object
        r.name = f"InnerNeonRing_{idx}"
        set_smooth(r)
        r.data.materials.append(mat)

    # Outer sculptural gyroscopic chrome & neon rings
    ring_specs = [
        ("GyroChromeOuter", 1.18, 0.055, (math.radians(66), math.radians(18), math.radians(-14)), chrome_mat),
        ("GyroNeonCyan", 1.24, 0.014, (math.radians(66), math.radians(18), math.radians(-14)), neon_cyan),
        ("GyroRoseMid", 0.96, 0.042, (math.radians(-58), math.radians(-28), math.radians(32)), rose_chrome),
        ("GyroNeonMagenta", 1.01, 0.013, (math.radians(-58), math.radians(-28), math.radians(32)), neon_magenta),
        ("GyroDarkOuter", 1.42, 0.032, (math.radians(22), math.radians(-68), math.radians(15)), dark_steel),
        ("GyroNeonAmber", 1.46, 0.010, (math.radians(22), math.radians(-68), math.radians(15)), neon_amber),
    ]
    for name, maj_r, min_r, rot, mat in ring_specs:
        bpy.ops.mesh.primitive_torus_add(
            major_radius=maj_r,
            minor_radius=min_r,
            major_segments=120,
            minor_segments=32,
            location=center,
            rotation=rot,
        )
        ring = bpy.context.active_object
        ring.name = name
        set_smooth(ring)
        ring.data.materials.append(mat)

    # Orbiting glass & chrome spheres
    orbs = [
        ((-1.55, -0.55, 2.35), 0.14, chrome_mat),
        ((1.62, -0.35, 1.32), 0.18, glass_cyan),
        ((-1.15, 0.72, 1.05), 0.11, rose_chrome),
        ((1.22, 0.65, 2.55), 0.12, chrome_mat),
        ((0.45, -1.25, 0.88), 0.08, neon_cyan),
        ((-0.65, -1.10, 2.58), 0.06, neon_magenta),
    ]
    for idx, (loc, rad, mat) in enumerate(orbs):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=rad, location=loc)
        orb = bpy.context.active_object
        orb.name = f"OrbitOrb_{idx}"
        set_smooth(orb)
        orb.data.materials.append(mat)

    # Background architectural monolith arc + vertical neon light tubes
    num_pillars = 7
    arc_radius = 5.4
    for i in range(num_pillars):
        t = i / (num_pillars - 1)  # 0..1
        angle = math.radians(-56 + t * 112)
        px = math.sin(angle) * arc_radius
        py = math.cos(angle) * arc_radius
        height = 5.2 + 0.8 * math.cos(angle * 1.4)

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, height / 2.0))
        pillar = bpy.context.active_object
        pillar.name = f"Monolith_{i}"
        pillar.scale = (0.52, 0.36, height)
        pillar.rotation_euler = (0.0, 0.0, -angle)
        bpy.ops.object.transform_apply(scale=True)
        add_bevel(pillar, width=0.02, segments=2)
        pillar.data.materials.append(dark_steel)

        # Vertical neon tube placed in front-edge between monoliths
        if i < num_pillars - 1:
            angle_mid = math.radians(-56 + (t + 0.5 / (num_pillars - 1)) * 112)
            lx = math.sin(angle_mid) * (arc_radius - 0.15)
            ly = math.cos(angle_mid) * (arc_radius - 0.15)
            tube_h = 4.4
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=24, radius=0.022, depth=tube_h, location=(lx, ly, tube_h / 2.0 + 0.15)
            )
            tube = bpy.context.active_object
            tube.name = f"BackNeonTube_{i}"
            set_smooth(tube)
            if i % 3 == 0:
                tube.data.materials.append(neon_cyan)
            elif i % 3 == 1:
                tube.data.materials.append(neon_magenta)
            else:
                tube.data.materials.append(neon_violet)

    # Huge background neon portal ring framing the sculpture
    bpy.ops.mesh.primitive_torus_add(
        major_radius=2.65,
        minor_radius=0.026,
        major_segments=128,
        minor_segments=24,
        location=(0.0, 2.8, 2.35),
        rotation=(math.radians(90), 0.0, 0.0),
    )
    portal = bpy.context.active_object
    portal.name = "BackgroundPortalRing"
    set_smooth(portal)
    portal.data.materials.append(neon_violet)

    # Studio area lights
    def add_area_light(name, loc, target, color, energy, sx, sy):
        light_data = bpy.data.lights.new(name=name, type="AREA")
        light_data.shape = "RECTANGLE"
        light_data.size = sx
        light_data.size_y = sy
        light_data.color = color
        light_data.energy = energy
        light_obj = bpy.data.objects.new(name=name, object_data=light_data)
        bpy.context.collection.objects.link(light_obj)
        light_obj.location = loc
        point_at(light_obj, target)

    add_area_light("KeyCyanLeft", (-4.2, -2.8, 3.2), center, (0.35, 0.88, 1.0), 220.0, 2.4, 3.0)
    add_area_light("RimMagentaRight", (4.4, -1.6, 2.8), center, (1.0, 0.25, 0.58), 240.0, 2.2, 2.8)
    add_area_light("TopSoftFill", (0.0, -1.2, 5.8), center, (0.88, 0.92, 1.0), 110.0, 3.2, 2.2)

    # World shader
    world = bpy.data.worlds.new("DarkStudioWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.004, 0.006, 0.014, 1.0)
    bg.inputs["Strength"].default_value = 0.5

    # Camera with gentle DOF
    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 48.0
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = (Vector((0.0, -6.2, 1.85)) - Vector(center)).length
    cam_data.dof.aperture_fstop = 3.2

    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -6.2, 1.85)
    point_at(cam_obj, (0.0, 0.0, 1.62))
    bpy.context.scene.camera = cam_obj


def configure_render(output_path, samples, res_x, res_y):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6
    scene.cycles.sample_clamp_indirect = 8.0

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"

    # AgX filmic tone mapping
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.2

    # Compositor bloom (Fog Glow)
    scene.use_nodes = True
    tree = scene.node_tree
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    rl = nodes.new("CompositorNodeRLayers")
    glare = nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = 1.15
    glare.size = 7
    glare.mix = 0.0

    comp = nodes.new("CompositorNodeComposite")
    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], comp.inputs["Image"])

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    scene.render.filepath = output_path


def main():
    output_path, samples, res_x, res_y = parse_args()
    clear_scene()
    build_scene()
    configure_render(output_path, samples, res_x, res_y)
    bpy.ops.render.render(write_still=True)
    print(f"RENDER_DONE: {output_path}")


if __name__ == "__main__":
    main()
