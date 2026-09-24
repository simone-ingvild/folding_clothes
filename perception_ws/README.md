# VLA ROS 2

## Setup

have you setup realsense. For this project we update it to work with lyrical luth ros2. 
[Upgrade realsense depth camera to lyrical ros2](upgrade_realsense_cam.md)

```bash
export PYTHONPATH=~/folding_clothes/perception_ws/src/vla_publisher:$PYTHONPATH
```


```bash
cd perception_ws/
colcon build 
source /opt/ros/lyrical/setup.bash
source ~/realsense_ws/install/setup.bash
source ~/folding_clothes/perception_ws/install/setup.bash
source install/setup.bash
```

## Run

```bash
colcon build 
ros2 run vla_publisher vla_publisher 
```
## OR
```bash
colcon build 
python ~/folding_clothes/perception_ws/src/vla_publisher/vla_publisher/vla_wrapper.py
```
