from setuptools import setup, find_packages

package_name = 'robot_integration'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(),
    package_data={'robot_integration': [
    'camera/*.pt',
    'camera/stopping_test/*.png',
    'camera/folding_stopping_test/images/*.png',
]},
    include_package_data=True,
    data_files=[
        (
            'share/ament_index/resource_index/packages',
            ['resource/' + package_name]
        ),
        (
            'share/' + package_name,
            ['package.xml']
        ),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Rikke',
    maintainer_email='your@email.com',
    description='ROS 2 interface for the UR5e robot and gripper.',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'move_test = robot_integration.robot.move_test:main',
            'gripper_test = robot_integration.robot.gripper_test:main',
            'gripper_teleop = robot_integration.robot.gripper_teleop:main',
            'moveit_test = robot_integration.robot.moveit_test:main',
            'moveit_controller = robot_integration.robot.moveit_controller:main',
            'grasp_point_pipeline = robot_integration.camera.grasp_point_pipeline:main',
            'teleop_3dmouse = robot_integration.robot.teleop_3dmouse:main',
            'robot_teleop_node = robot_integration.robot.robot_teleop:main',
            'robot_teleop_ros = robot_integration.robot.robot_teleop_ros:main',
            'folding_stop_publisher = robot_integration.camera.folding_stop_publisher:main',
            'unfolding_stop_publisher = robot_integration.camera.unfolding_stop_publisher:main',
        ],
    },
    
)