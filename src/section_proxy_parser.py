"""Section proxy parsing for ETABS models."""

from typing import Any


def parse_section_proxies(
    section_proxies: list, material_proxies: list
) -> dict[str, dict[str, Any]]:
    """Parse section proxies into a lookup dictionary.

    Handles different section shapes from ETABS:
    - Rectangular: uses t2 (width) and t3 (depth)
    - Circle: uses t3 (diameter)
    - Pipe: uses t3 (outer diameter)
    - I-beam (IPE, etc.): treated as rectangular using t2 (width) and t3 (depth)

    Args:
        section_proxies: List of section proxy objects from ETABS model.
        material_proxies: List of material proxy objects from ETABS model.

    Returns:
        Dictionary mapping section name to section properties:
        {
            'section_name': {
                'material_type': str,  # 'Steel', 'Concrete', etc.
                'section_type': str,   # 'rectangular' or 'circular'
                'width': float,        # width in mm (for rectangular)
                'depth': float,        # depth in mm (for rectangular)
                'diameter': float,     # diameter in mm (for circular)
            }
        }
    """
    # Build material lookup dictionary
    material_dict = {}
    for mat_proxy in material_proxies:
        mat_name = getattr(mat_proxy, "name", None)
        if not mat_name:
            continue
        mat_properties = getattr(mat_proxy, "properties", {})
        mat_general_data = mat_properties.get("General Data", {})
        mat_type = mat_general_data.get("Type", "Concrete")
        material_dict[mat_name] = mat_type

    section_dict = {}

    for proxy in section_proxies:
        section_name = getattr(proxy, "name", None)
        if not section_name:
            continue

        properties = getattr(proxy, "properties", {})
        general_data = properties.get("General Data", {})
        section_dims = properties.get("Section Dimensions", {})

        # Get material name and look up its type
        material_name = general_data.get("Material", "Unknown")
        material_type = material_dict.get(material_name, "Concrete")

        # Get section shape
        section_shape = general_data.get("Section Shape", "Rectangular")

        # Parse dimensions based on shape
        if section_shape in ["Circle", "Round"]:
            # Circular section: t3 is diameter
            section_dict[section_name] = {
                "material_type": material_type,
                "section_type": "circular",
                "diameter": section_dims.get("t3", 0),
            }
        elif section_shape == "Pipe":
            # Pipe (circular hollow): t3 is outer diameter
            section_dict[section_name] = {
                "material_type": material_type,
                "section_type": "circular",
                "diameter": section_dims.get("t3", 0),
            }
        else:
            # Rectangular, I-beam, or any other shape: treat as rectangular
            # For I-beams: t2 is flange width, t3 is total depth
            section_dict[section_name] = {
                "material_type": material_type,
                "section_type": "rectangular",
                "width": section_dims.get("t2", 0),
                "depth": section_dims.get("t3", 0),
            }

    return section_dict


def parse_shell_sections(
    section_proxies: list, material_proxies: list
) -> dict[str, dict[str, Any]]:
    """Parse shell section proxies into a lookup dictionary.

    Args:
        section_proxies: List of section proxy objects from ETABS model.
        material_proxies: List of material proxy objects from ETABS model.

    Returns:
        Dictionary mapping section name to shell section properties:
        {
            'section_name': {
                'material_type': str,   # 'Steel', 'Concrete', etc.
                'thickness': float,     # thickness in mm
            }
        }
    """
    # Build material lookup dictionary
    material_dict = {}
    for mat_proxy in material_proxies:
        mat_name = getattr(mat_proxy, "name", None)
        if not mat_name:
            continue
        mat_properties = getattr(mat_proxy, "properties", {})
        mat_general_data = mat_properties.get("General Data", {})
        mat_type = mat_general_data.get("Type", "Concrete")
        material_dict[mat_name] = mat_type

    shell_dict = {}

    for proxy in section_proxies:
        # Only process shell sections
        section_type = getattr(proxy, "type", None)
        if section_type != "Shell Section":
            continue

        section_name = getattr(proxy, "name", None)
        if not section_name:
            continue

        properties = getattr(proxy, "properties", {})
        general_data = properties.get("General Data", {})
        property_data = properties.get("Property Data", {})

        # Get material name and look up its type
        material_name = general_data.get("Material", "Unknown")
        material_type = material_dict.get(material_name, "Concrete")

        # Get thickness
        thickness_data = property_data.get("Thickness", {})
        if isinstance(thickness_data, dict):
            thickness = thickness_data.get("value", 0)
        else:
            thickness = thickness_data if thickness_data else 0

        shell_dict[section_name] = {
            "material_type": material_type,
            "thickness": float(thickness),
        }

    return shell_dict
