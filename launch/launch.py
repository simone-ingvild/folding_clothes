# from ROS documentation https://docs.ros.org/en/galactic/Tutorials/Intermediate/Launch/Using-Substitutions.html
# https://docs.ros.org/en/foxy/Tutorials/Intermediate/Launch/Creating-Launch-Files.html

from launch import LaunchDescription
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, TextSubstitution



def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('teleop', default_value='true'),
        # IncludeLaunchDescription(
        #     PythonLaunchDescriptionSource([
        #         PathJoinSubstitution([
        #             FindPackageShare('realsense2_camera'),
        #             'launch/rs_launch.py'
        #         ])
        #     ])),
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
        # ),
        # IncludeLaunchDescription(
        #     PythonLaunchDescriptionSource([
        #         PathJoinSubstitution([
        #             FindPackageShare('ur_moveit_config'),
        #             'launch/ur_moveit.launch.py'
        #         ])
        #     ]),
        #     launch_arguments={
        #         'ur_type': 'ur5e',
        #         'launch_rviz': 'false',
        #         }.items()   
        #),
        # Node(
        #     package='vla_publisher',
        #     executable='manual_prompter',
        #     name='sim'
        # # ),
        # Node(
        #     package='vla_publisher',
        #     executable='vla_wrapper',
        #     name='sim'
        # ),
        
        # Node(
        #     package='robot_integration',
        #     executable='moveit_controller',
        #     name='sim'
        # ),
        Node(
            package= 'onrobot_2fg7',
            executable= 'grip',
            arguments=['--ros-args', '-p', 'ip:=192.168.1.101']
        ),

        # SpaceMouse teleop via the driver's twist_controller.
        # Disable with: ros2 launch launch/launch.py teleop:=false
        Node(
            package='robot_integration',
            executable='robot_teleop_ros',
            name='robot_teleop_ros',
            output='screen',
            condition=IfCondition(LaunchConfiguration('teleop')),
            parameters=[{
                'max_lin': 0.05,
                'max_ang': 0.25,
                'frame': 'base',
            }],
        ),
    ])