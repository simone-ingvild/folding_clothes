from setuptools import setup, find_packages

package_name = 'robot_integration'

setup(
    name=package_name,
    version='0.0.1',
    packages=find_packages(),
    data_files=[
        ('share/ament_index/resource_index/packages',
         ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Rikke',
    maintainer_email='your@email.com',
    description='ROS 2 interface for the UR5e robot and gripper.',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
        'robot_node = robot_integration.main:main',
        'move_test = robot_integration.robot.move_test:main',
        ],
    },
)

