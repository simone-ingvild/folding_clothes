# from ROS documentation https://docs.ros.org/en/galactic/Tutorials/Intermediate/Launch/Using-Substitutions.html
# https://docs.ros.org/en/foxy/Tutorials/Intermediate/Launch/Creating-Launch-Files.html
#
# Som launch.py, plus unfolding-pipelinen: LPAP-noden (grasp-pixel, /folding/unfolding_status og
# /folding/garment_measurements til check_fold_done) og aligned depth fra kameraet, som LPAP kræver.
# Med SpaceMouse: robot_teleop_ros skifter til twist_controller ved start, så VLA/MoveIt kan ikke
# bevæge armen mens den kører (kun griber/teleop og perception).

from launch import LaunchDescription
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from pathlib import Path

from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, TextSubstitution

# LPAP-noden er ikke en ROS-entry point; den køres som script med LPAP-miljøets Python (se README)
REPO = Path(__file__).resolve().parents[1]
LPAP_SCRIPT = REPO / 'robot_integration' / 'robot_integration' / 'camera' / 'lpap_grasp_publisher.py'
LPAP_PYTHON = Path.home() / 'ros2_ws' / 'lpap_venv' / 'bin' / 'python3'


def generate_launch_description():
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource([
                PathJoinSubstitution([
                    FindPackageShare('realsense2_camera'),
                    'launch/rs_launch.py'
                ])
            ]),
            launch_arguments={
                'align_depth.enable': 'true',  # LPAP bruger /camera/camera/aligned_depth_to_color/image_raw
                }.items()
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource([
                PathJoinSubstitution([
                    FindPackageShare('ur_robot_driver'),
                    'launch/ur_control.launch.py'
                ])
              ]),
            launch_arguments={
                'ur_type': 'ur5e',
                'robot_ip': '192.168.1.101',
                'reverse_ip': '192.168.1.100',
                'launch_rviz': 'false',
                }.items() 
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource([
                PathJoinSubstitution([
                    FindPackageShare('ur_moveit_config'),
                    'launch/ur_moveit.launch.py'
                ])
            ]),
            launch_arguments={
                'ur_type': 'ur5e',
                'launch_rviz': 'false',
                }.items()   
        ),
        # Node(
        #     package='vla_publisher',
        #     executable='manual_prompter',
        #     name='sim'
        # # ),
        Node(
            package='vla_publisher',
            executable='vla_wrapper',
            name='sim'
        ),
        # Unfolding: YOLO + LPAP, publicerer unfolding_status og garment_measurements
        ExecuteProcess(
            cmd=[str(LPAP_PYTHON), str(LPAP_SCRIPT)],
            name='lpap_grasp_publisher',
            output='screen',
        ),
        # Fold-STOP for "fold the shirt right/left" - kræver at LPAP-noden kører
        Node(
            package='vla_publisher',
            executable='check_fold_done',
            name='check_fold_done'
        ),

        Node(
            package='robot_integration',
            executable='moveit_controller',
            name='sim'
        ),
        Node(
            package= 'onrobot_2fg7',
            executable= 'grip',
            arguments=['--ros-args', '-p', 'ip:=192.168.1.101']
        ),
        Node(
            package='robot_integration',
            executable='robot_teleop_ros',
            name='robot_teleop_ros',
            output='screen',
            parameters=[{
                'max_lin': 0.1,
                'max_ang': 0.4,
                'frame': 'base',
            }],
        ),

    ])