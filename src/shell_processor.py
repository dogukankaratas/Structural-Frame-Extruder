"""Shell/surface extrusion utilities for ETABS models."""

import uuid

import numpy as np
import trimesh
from specklepy.objects.geometry import Mesh


def extrude_shell_mesh(
    shell_mesh: Mesh, thickness: float, color: int, opacity: float
) -> Mesh:
    """Extrude a shell mesh by its thickness.

    Args:
        shell_mesh: Original shell mesh from ETABS.
        thickness: Thickness of the shell in mm.
        color: ARGB color integer.
        opacity: Opacity value (0.0 to 1.0).

    Returns:
        Extruded Speckle Mesh object.
    """
    # Get vertices from shell mesh
    vertices = shell_mesh.vertices
    faces = shell_mesh.faces

    # Convert flat vertex list to array of points
    num_vertices = len(vertices) // 3
    points = np.array(vertices).reshape(num_vertices, 3)

    # Parse faces to get triangles
    triangles = []
    i = 0
    while i < len(faces):
        vertex_count = faces[i]
        if vertex_count == 3:
            # Triangle face
            triangles.append([faces[i + 1], faces[i + 2], faces[i + 3]])
        elif vertex_count == 4:
            # Quad face - split into two triangles
            v0, v1, v2, v3 = faces[i + 1], faces[i + 2], faces[i + 3], faces[i + 4]
            triangles.append([v0, v1, v2])
            triangles.append([v0, v2, v3])
        i += vertex_count + 1

    if not triangles:
        return None

    # Create trimesh from the shell
    try:
        shell_trimesh = trimesh.Trimesh(vertices=points, faces=triangles)
    except Exception:
        return None

    # Calculate face normals for extrusion direction
    shell_trimesh.fix_normals()

    # Extrude by creating offset vertices along normals
    vertex_normals = shell_trimesh.vertex_normals
    offset_vertices = points + vertex_normals * thickness

    # Combine original and offset vertices
    all_vertices = np.vstack([points, offset_vertices])

    # Create faces for the extruded solid
    new_faces = []

    # Add bottom faces (original mesh)
    for tri in triangles:
        new_faces.append(tri)

    # Add top faces (offset mesh, reversed for correct normal)
    for tri in triangles:
        new_faces.append([tri[2] + num_vertices, tri[1] + num_vertices, tri[0] + num_vertices])

    # Add side faces connecting bottom and top
    # Find boundary edges
    edges = {}
    for tri in triangles:
        for j in range(3):
            v1 = tri[j]
            v2 = tri[(j + 1) % 3]
            edge = tuple(sorted([v1, v2]))
            edges[edge] = edges.get(edge, 0) + 1

    # Boundary edges appear only once
    boundary_edges = [edge for edge, count in edges.items() if count == 1]

    # Create side faces for boundary edges
    for v1, v2 in boundary_edges:
        # Create quad as two triangles
        new_faces.append([v1, v2, v2 + num_vertices])
        new_faces.append([v1, v2 + num_vertices, v1 + num_vertices])

    # Create trimesh for the extruded solid
    try:
        extruded_trimesh = trimesh.Trimesh(vertices=all_vertices, faces=new_faces)
    except Exception:
        return None

    # Convert to Speckle mesh format
    vertices_flat = [coord for vertex in extruded_trimesh.vertices for coord in vertex]

    faces_flat = []
    for face in extruded_trimesh.faces:
        faces_flat.append(3)
        faces_flat.extend([int(idx) for idx in face])

    # Create Speckle mesh
    speckle_mesh = Mesh(vertices=vertices_flat, faces=faces_flat, colors=[], units="mm")
    speckle_mesh.applicationId = str(uuid.uuid4())

    return speckle_mesh
