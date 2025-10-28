"""3D mesh creation utilities using trimesh and conversion to Speckle meshes."""

import uuid

import numpy as np
import trimesh
from specklepy.objects.geometry import Mesh
from specklepy.objects.other import RenderMaterial


def create_rectangular_mesh(
    start_point: np.ndarray,
    end_point: np.ndarray,
    width: float,
    depth: float,
    color: int,
    opacity: float,
) -> Mesh:
    """Create a rectangular box mesh aligned with a baseline.

    Args:
        start_point: Start point [x, y, z] of the baseline in mm.
        end_point: End point [x, y, z] of the baseline in mm.
        width: Width of the box in mm.
        depth: Depth of the box in mm.
        color: ARGB color integer.
        opacity: Opacity value (0.0 to 1.0).

    Returns:
        Speckle Mesh object with render material.
    """
    direction = end_point - start_point
    length = np.linalg.norm(direction)

    if length == 0:
        return None

    # Create a box centered at the origin
    box = trimesh.creation.box((width, depth, length))

    # Calculate the midpoint of the frame
    midpoint = (start_point + end_point) / 2

    # Calculate the rotation to align the box with the frame direction
    rotation_matrix = trimesh.geometry.align_vectors([0, 0, 1], direction)

    # Apply rotation and translation to place the box at the correct position
    box.apply_transform(rotation_matrix)
    box.apply_translation(midpoint)

    # Convert to Speckle mesh
    return trimesh_to_speckle_mesh(box, opacity, color)


def create_circular_mesh(
    start_point: np.ndarray,
    end_point: np.ndarray,
    diameter: float,
    color: int,
    opacity: float,
) -> Mesh:
    """Create a circular cylinder mesh aligned with a baseline.

    Args:
        start_point: Start point [x, y, z] of the baseline in mm.
        end_point: End point [x, y, z] of the baseline in mm.
        diameter: Diameter of the cylinder in mm.
        color: ARGB color integer.
        opacity: Opacity value (0.0 to 1.0).

    Returns:
        Speckle Mesh object with render material.
    """
    direction = end_point - start_point
    length = np.linalg.norm(direction)

    if length == 0:
        return None

    radius = diameter / 2.0

    # Create a cylinder centered at the origin
    cylinder = trimesh.creation.cylinder(radius, length)

    # Calculate the midpoint of the frame
    midpoint = (start_point + end_point) / 2

    # Calculate the rotation to align the cylinder with the frame direction
    rotation_matrix = trimesh.geometry.align_vectors([0, 0, 1], direction)

    # Apply rotation and translation
    cylinder.apply_transform(rotation_matrix)
    cylinder.apply_translation(midpoint)

    # Convert to Speckle mesh
    return trimesh_to_speckle_mesh(cylinder, opacity, color)


def trimesh_to_speckle_mesh(mesh: trimesh.Trimesh, opacity: float, color: int) -> Mesh:
    """Convert a trimesh object to a Speckle Mesh with render material.

    Args:
        mesh: Trimesh object to convert.
        opacity: Opacity value (0.0 to 1.0).
        color: ARGB color integer for the material.

    Returns:
        Speckle Mesh object with render material applied.
    """
    # Flatten vertices: [[x1,y1,z1], [x2,y2,z2], ...] -> [x1,y1,z1,x2,y2,z2,...]
    vertices = [coord for vertex in mesh.vertices for coord in vertex]

    # Convert faces: trimesh uses triangle faces [[v1,v2,v3], ...]
    faces = []
    for face in mesh.faces:
        faces.append(3)  # Triangle has 3 vertices
        faces.extend([int(vertex) for vertex in face])

    # Create Speckle mesh without colors
    speckle_mesh = Mesh(vertices=vertices, faces=faces, colors=[], units="mm")

    # Set a unique applicationId for this mesh
    speckle_mesh.applicationId = str(uuid.uuid4())

    return speckle_mesh
