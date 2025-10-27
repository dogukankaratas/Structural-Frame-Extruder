import numpy as np
from pydantic import Field
from speckle_automate import (
    AutomateBase,
    AutomationContext,
    execute_automate_function,
)
from specklepy.objects.base import Base

from flatten import flatten_base
from src.material_colors import get_color_for_material
from src.mesh_builder import create_circular_mesh, create_rectangular_mesh
from src.model_manager import get_or_create_extruded_model
from src.section_proxy_parser import parse_section_proxies


class FunctionInputs(AutomateBase):
    """Input parameters for the frame mesh extruder function.

    Attributes:
        opacity: Transparency of the extruded meshes (0.0 = transparent, 1.0 = opaque).
    """

    opacity: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        title="Mesh Opacity",
        description="Transparency of the extruded meshes (0.0-1.0).",
    )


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

    if not section_dict:
        automate_context.mark_run_failed(
            "No section proxies found in model. "
            "Ensure ETABS model was sent with section properties."
        )
        return

    frame_mesh_map = {}
    failed_count = 0
    success_count = 0

    opacity = function_inputs.opacity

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
            # get section property name from frame
            properties = getattr(frame, "properties", {})
            assignments = properties.get("Assignments", {})
            section_name = assignments.get("Section Property")

            if not section_name or section_name not in section_dict:
                failed_count += 1
                continue

            section = section_dict[section_name]

            # get color based on material type
            material_type = section["material_type"]
            color = get_color_for_material(material_type)
            print(
                f"Frame {section_name}: material={material_type}, color={color} (0x{color:08X})"
            )

            # get displayValue which contains the Line geometry
            display_value = getattr(frame, "displayValue", None)
            if not display_value or len(display_value) == 0:
                failed_count += 1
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
                continue

            start_point = np.array([start.x, start.y, start.z])
            end_point = np.array([end.x, end.y, end.z])

            if section["section_type"] == "circular":
                diameter = section["diameter"]
                if diameter <= 0:
                    failed_count += 1
                    continue
                mesh = create_circular_mesh(
                    start_point, end_point, diameter, color, opacity
                )
            else:
                width = section["width"]
                depth = section["depth"]
                if width <= 0 or depth <= 0:
                    failed_count += 1
                    continue
                mesh = create_rectangular_mesh(
                    start_point, end_point, width, depth, color, opacity
                )

            if mesh:
                frame_mesh_map[id(frame)] = mesh
                success_count += 1
            else:
                failed_count += 1

        except Exception as e:
            print(f"Failed to process frame: {e}")
            failed_count += 1

    if not frame_mesh_map:
        automate_context.mark_run_failed(
            f"Failed to process any frames. {failed_count} frames had errors. "
            "Check that frames have valid section assignments and geometry."
        )
        return

    # modify the displayValue of frames in place
    for obj in flatten_base(root_object):
        if getattr(obj, "type", None) == "FRAME" and id(obj) in frame_mesh_map:
            obj.displayValue = [frame_mesh_map[id(obj)]]

    # get or create the extruded model
    try:
        model_id = get_or_create_extruded_model(automate_context)

        # create version with the modified root object
        version = automate_context.create_new_version_in_project(
            root_object=root_object,
            model_id=model_id,
            version_message=f"Extruded {success_count} frames",
        )

        # Report success
        success_msg = f"Successfully extruded {success_count} frames"
        if failed_count > 0:
            success_msg += f" ({failed_count} frames failed processing)"

        automate_context.mark_run_success(success_msg)

    except Exception as e:
        automate_context.mark_run_failed(f"Failed to create extruded model: {e!s}")


# make sure to call the function with the executor
if __name__ == "__main__":
    # NOTE: always pass in the automate function by its reference; do not invoke it!

    # Pass in the function reference with the inputs schema to the executor.
    execute_automate_function(automate_function, FunctionInputs)
