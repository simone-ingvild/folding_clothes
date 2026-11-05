# from ROS documentation https://docs.ros.org/en/galactic/Tutorials/Intermediate/Launch/Using-Substitutions.html
# https://docs.ros.org/en/foxy/Tutorials/Intermediate/Launch/Creating-Launch-Files.html

from launch import LaunchDescription
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import PathJoinSubstitution, TextSubstitution



def generate_launch_description():
    return LaunchDescription([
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
        ),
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

        # Node (
        #     package= 'robot_integration',
        #     executable= 'robot_teleop_node',
        #     name='spacemouse_teleop_node',
        #     output='screen',
        #     parameters=[{
        #         'linear_scale': 0.15,
        #         'angular_scale': 0.3,
        #         'dead_zone': 0.08,
        #         'publish_rate': 50.0
        #     }]
        # )
    ])