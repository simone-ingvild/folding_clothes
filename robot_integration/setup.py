
from setuptools import setup, find_packages

package_name = 'robot_integration'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(),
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
            'moveit_test = robot_integration.robot.moveit_test:main',
            'moveit_controller = robot_integration.robot.moveit_controller:main',
            'grasp_point_pipeline = robot_integration.camera.grasp_point_pipeline:main',
            'unfolding_controller = robot_integration.robot.unfolding_controller:main',
            'calibration_point_test = robot_integration.robot.calibration_point_test:main',
            'offline_unfolding_planner = robot_integration.camera.offline_unfolding_planner:main',
            'lpap_grasp_publisher = robot_integration.camera.lpap_grasp_publisher:main',
            'camera_to_robot_tf = robot_integration.camera.camera_to_robot_tf_publisher:main',
        ],
    },
)
