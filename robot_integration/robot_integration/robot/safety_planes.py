import numpy as np

from geometry_msgs.msg import Pose
from moveit_msgs.msg import CollisionObject
from shape_msgs.msg import SolidPrimitive


# Safety planes copied from the UR installation file (ur_inst, SafetySettings).
# Only enabled planes are listed. Values are in the UR "base" frame,
# which is base_link rotated 180 degrees about z.
#
# UR plane convention (checked against the taught feature points):
#   allowed side:    dot(normal, p) + distance_to_origin >= 0
#   restricted side: dot(normal, p) + distance_to_origin <  0
SAFETY_PLANES = [
    {
        "name": "plane_2_left",
        "normal": [0.7773683681429312, -0.6284344309331686, 0.02772338775295713],
        "distance_to_origin": 0.23092027858951106,
    },
    {
        "name": "plane_3_right",
        "normal": [-0.6797261759378292, 0.7331821193002891, 0.0204035703560006],
        "distance_to_origin": 0.796538380109926,
    },
    {
        "name": "plane_4_front",
        "normal": [0.696777593954044, 0.7162401323473504, 0.03874348175710754],
        "distance_to_origin": 0.6057593238319261,
    },
    {
        "name": "plane_5_back",
        "normal": [-0.715524733434614, -0.6951346960212478, -0.06936937530907994],
        "distance_to_origin": 0.15038932030084168,
    },
    {
        "name": "plane_6_bottom",
        "normal": [-0.02266947104987933, -0.03059102930689459, 0.9992748791039748],
        "distance_to_origin": -0.09297241550991801,
    },
]

PLANE_FRAME = "base"

# Size of the box that represents each plane.
PLANE_SIZE_M = 3.0
PLANE_THICKNESS_M = 0.02

# The UR controller only checks the elbow and the flange against the planes.
# These links stay near the base, where they would touch the bottom and back
# planes in normal poses, so MoveIt ignores them like the UR controller does.
IGNORED_LINKS = [
    "base_link_inertia",
    "shoulder_link",
    "upper_arm_link",
]


def _quaternion_from_z_to(normal):
    """Quaternion (x, y, z, w) rotating the z-axis onto ``normal``."""
    z_axis = np.array([0.0, 0.0, 1.0])
    axis = np.cross(z_axis, normal)
    sin_angle = np.linalg.norm(axis)
    cos_angle = np.dot(z_axis, normal)

    if sin_angle < 1e-9:
        if cos_angle > 0:
            return 0.0, 0.0, 0.0, 1.0
        return 1.0, 0.0, 0.0, 0.0

    axis = axis / sin_angle
    half_angle = np.arctan2(sin_angle, cos_angle) / 2.0

    x, y, z = axis * np.sin(half_angle)
    return float(x), float(y), float(z), float(np.cos(half_angle))


def make_plane_collision_object(plane):
    """
    Build a thin box that lies just on the restricted side of a UR safety plane.
    """
    normal = np.array(plane["normal"], dtype=float)
    normal = normal / np.linalg.norm(normal)

    # Closest point on the plane to the origin, moved half a box thickness
    # into the restricted side.
    point_on_plane = -plane["distance_to_origin"] * normal
    center = point_on_plane - normal * (PLANE_THICKNESS_M / 2.0)

    box = SolidPrimitive()
    box.type = SolidPrimitive.BOX
    box.dimensions = [PLANE_SIZE_M, PLANE_SIZE_M, PLANE_THICKNESS_M]

    pose = Pose()
    pose.position.x, pose.position.y, pose.position.z = (float(v) for v in center)
    (
        pose.orientation.x,
        pose.orientation.y,
        pose.orientation.z,
        pose.orientation.w,
    ) = _quaternion_from_z_to(normal)

    collision_object = CollisionObject()
    collision_object.header.frame_id = PLANE_FRAME
    collision_object.id = plane["name"]
    collision_object.primitives.append(box)
    collision_object.primitive_poses.append(pose)
    collision_object.operation = CollisionObject.ADD

    return collision_object


def add_safety_planes(planning_scene):
    """
    Add all UR safety planes to a MoveIt planning scene.
    """
    for plane in SAFETY_PLANES:
        planning_scene.apply_collision_object(
            make_plane_collision_object(plane)
        )

        for link in IGNORED_LINKS:
            planning_scene.allowed_collision_matrix.set_entry(
                plane["name"], link, True
            )

    planning_scene.current_state.update()
