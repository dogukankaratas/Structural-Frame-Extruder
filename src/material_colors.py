"""Material colors for frame visualization."""

# ARGB color integers for material types
STEEL_COLOR = 0xFF4682B4      # Steel blue
CONCRETE_COLOR = 0xFF808080   # Gray
DEFAULT_COLOR = 0xFFC0C0C0    # Light gray


def get_color_for_material(material_type: str) -> int:
    """Get ARGB color integer for material type.

    Args:
        material_type: Material type from ETABS ('Steel', 'Concrete', etc.).

    Returns:
        ARGB color as integer.
    """
    material_upper = material_type.upper()

    if "STEEL" in material_upper:
        return STEEL_COLOR
    elif "CONCRETE" in material_upper:
        return CONCRETE_COLOR
    else:
        return DEFAULT_COLOR
