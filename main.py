import numpy as np
from pydantic import Field
from speckle_automate import (
    AutomateBase,
    AutomationContext,
    execute_automate_function,
)
from specklepy.objects.base import Base
from specklepy.objects.other import RenderMaterial
from specklepy.objects.proxies import RenderMaterialProxy

from flatten import flatten_base
from src.material_colors import get_color_for_material
from src.mesh_builder import create_circular_mesh, create_rectangular_mesh
from src.model_manager import get_or_create_extruded_model
from src.section_proxy_parser import parse_section_proxies, parse_shell_sections
from src.shell_processor import extrude_shell_mesh


class FunctionInputs(AutomateBase):
    """Input parameters for the frame mesh extruder function.

    Currently no user-configurable inputs.
    """
    pass


def automate_function(
    automate_context: AutomationContext,
    function_inputs: FunctionInputs,
) -> None:
    """Process ETABS frames and create extruded mesh representations.

    Args:
        automate_context: Context with access to Speckle project data and methods
            for reporting results.
        function_inputs: User-defined input parameters.
    """
    root_object = automate_context.receive_version()

    # get section and material proxies
    section_proxies = getattr(root_object, "sectionProxies", [])
    material_proxies = getattr(root_object, "materialProxies", [])

    # parse section proxies to build section property lookup
    section_dict = parse_section_proxies(section_proxies, material_proxies)
    shell_dict = parse_shell_sections(section_proxies, material_proxies)

    if not section_dict and not shell_dict:
        automate_context.mark_run_failed(
            "No section proxies found in model. "
            "Ensure ETABS model was sent with section properties."
        )
        return

    frame_mesh_map = {}
    shell_mesh_map = {}
    material_mesh_map = {}  # Map from material_type to list of mesh applicationIds
    failed_count = 0
    success_count = 0
    failed_objects = []  # Track failed objects with reasons

    opacity = 1.0  # Fixed opacity value

    frames = [
        obj
        for obj in flatten_base(root_object)
        if getattr(obj, "type", None) == "FRAME"
    ]

    if not frames:
        automate_context.mark_run_failed("No FRAME objects found in model.")
        return

    for frame in frames:
        try:
            frame_name = getattr(frame, "name", "Unknown")

            # get section property name from frame
            properties = getattr(frame, "properties", {})
            assignments = properties.get("Assignments", {})
            section_name = assignments.get("Section Property")

            if not section_name:
                failed_count += 1
                failed_objects.append(f"Frame '{frame_name}': No section property assigned")
                continue

            if section_name not in section_dict:
                failed_count += 1
                failed_objects.append(f"Frame '{frame_name}': Section '{section_name}' not found in section proxies")
                continue

            section = section_dict[section_name]

            # get color based on material type
            material_type = section["material_type"]
            color = get_color_for_material(material_type)

            # get displayValue which contains the Line geometry
            display_value = getattr(frame, "displayValue", None)
            if not display_value or len(display_value) == 0:
                failed_count += 1
                failed_objects.append(f"Frame '{frame_name}': No displayValue geometry")
                continue

            # displayValue is a list with references, get the first one
            line = (
                display_value[0] if isinstance(display_value, list) else display_value
            )

            # extract start and end points
            start = getattr(line, "start", None)
            end = getattr(line, "end", None)

            if not start or not end:
                failed_count += 1
                failed_objects.append(f"Frame '{frame_name}': Invalid line geometry (missing start/end points)")
                continue

            start_point = np.array([start.x, start.y, start.z])
            end_point = np.array([end.x, end.y, end.z])

            if section["section_type"] == "circular":
                diameter = section["diameter"]
                if diameter <= 0:
                    failed_count += 1
                    failed_objects.append(f"Frame '{frame_name}': Invalid diameter ({diameter}mm)")
                    continue
                mesh = create_circular_mesh(
                    start_point, end_point, diameter, color, opacity
                )
            else:
                width = section["width"]
                depth = section["depth"]
                if width <= 0 or depth <= 0:
                    failed_count += 1
                    failed_objects.append(f"Frame '{frame_name}': Invalid dimensions (w={width}mm, d={depth}mm)")
                    continue
                mesh = create_rectangular_mesh(
                    start_point, end_point, width, depth, color, opacity
                )

            if mesh:
                frame_mesh_map[id(frame)] = mesh

                # Track which meshes use which materials
                if material_type not in material_mesh_map:
                    material_mesh_map[material_type] = []
                material_mesh_map[material_type].append(mesh.applicationId)

                success_count += 1
            else:
                failed_count += 1
                failed_objects.append(f"Frame '{frame_name}': Mesh creation failed")

        except Exception as e:
            frame_name = getattr(frame, "name", "Unknown")
            failed_count += 1
            failed_objects.append(f"Frame '{frame_name}': {str(e)}")

    # Process shell objects
    shells = [
        obj
        for obj in flatten_base(root_object)
        if getattr(obj, "type", None) == "SHELL"
    ]

    for shell in shells:
        try:
            shell_name = getattr(shell, "name", "Unknown")

            # Get section property name from shell
            properties = getattr(shell, "properties", {})
            assignments = properties.get("Assignments", {})
            section_name = assignments.get("Section Property")

            if not section_name:
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': No section property assigned")
                continue

            if section_name not in shell_dict:
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': Section '{section_name}' not found in shell section proxies")
                continue

            shell_section = shell_dict[section_name]
            material_type = shell_section["material_type"]
            thickness = shell_section["thickness"]

            if thickness <= 0:
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': Invalid thickness ({thickness}mm)")
                continue

            color = get_color_for_material(material_type)

            # Get displayValue which contains the original mesh
            display_value = getattr(shell, "displayValue", None)
            if not display_value or len(display_value) == 0:
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': No displayValue geometry")
                continue

            # displayValue is a list with references, get the first one
            original_mesh = (
                display_value[0] if isinstance(display_value, list) else display_value
            )

            # Check if it's a mesh object
            if not hasattr(original_mesh, "vertices") or not hasattr(
                original_mesh, "faces"
            ):
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': Invalid mesh geometry")
                continue

            # Extrude the shell mesh
            extruded_mesh = extrude_shell_mesh(original_mesh, thickness, color, opacity)

            if extruded_mesh:
                shell_mesh_map[id(shell)] = extruded_mesh

                # Track which meshes use which materials
                if material_type not in material_mesh_map:
                    material_mesh_map[material_type] = []
                material_mesh_map[material_type].append(extruded_mesh.applicationId)

                success_count += 1
            else:
                failed_count += 1
                failed_objects.append(f"Shell '{shell_name}': Extrusion failed")

        except Exception as e:
            shell_name = getattr(shell, "name", "Unknown")
            failed_count += 1
            failed_objects.append(f"Shell '{shell_name}': {str(e)}")

    if not frame_mesh_map and not shell_mesh_map:
        automate_context.mark_run_failed(
            f"Failed to process any objects. {failed_count} objects had errors. "
            "Check that objects have valid section assignments and geometry."
        )
        return

    # modify the displayValue of frames and shells in place
    for obj in flatten_base(root_object):
        obj_type = getattr(obj, "type", None)
        if obj_type == "FRAME" and id(obj) in frame_mesh_map:
            obj.displayValue = [frame_mesh_map[id(obj)]]
        elif obj_type == "SHELL" and id(obj) in shell_mesh_map:
            obj.displayValue = [shell_mesh_map[id(obj)]]

    # Create RenderMaterialProxy objects for each material type
    material_proxies = []
    for material_type, mesh_ids in material_mesh_map.items():
        color = get_color_for_material(material_type)
        render_material = RenderMaterial(
            name=f"{material_type} Material",
            diffuse=color,
            opacity=opacity,
            emissive=-16777216,  # Black (no emission)
            metalness=0.0,
            roughness=1.0,
        )
        proxy = RenderMaterialProxy(objects=mesh_ids, value=render_material)
        material_proxies.append(proxy)

    # Add renderMaterialProxies to root object
    root_object["renderMaterialProxies"] = material_proxies

    # get or create the extruded model
    try:
        model_id = get_or_create_extruded_model(automate_context)

        # create version with the modified root object
        frame_count = len(frame_mesh_map)
        shell_count = len(shell_mesh_map)

        version = automate_context.create_new_version_in_project(
            root_object=root_object,
            model_id=model_id,
            version_message=f"Extruded {frame_count} frames and {shell_count} shells",
        )

        # Report success
        success_msg = (
            f"Successfully extruded {frame_count} frames and {shell_count} shells"
        )
        if failed_count > 0:
            success_msg += f"\n\n{failed_count} objects failed:\n"
            for failure in failed_objects:
                success_msg += f"  • {failure}\n"

        automate_context.mark_run_success(success_msg)

    except Exception as e:
        automate_context.mark_run_failed(f"Failed to create extruded model: {e!s}")


# make sure to call the function with the executor
if __name__ == "__main__":
    # NOTE: always pass in the automate function by its reference; do not invoke it!

    # Pass in the function reference with the inputs schema to the executor.
    execute_automate_function(automate_function, FunctionInputs)
