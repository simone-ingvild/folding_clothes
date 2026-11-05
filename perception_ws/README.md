# VLA ROS 2

## Install packages for SMOLV VLA
```bash
pip install 'lerobot[dataset]'
python3.14 -m pip install torch torchvision huggingface_hub transformers datasets einops safetensors 
python3.14 -m pip install lerobot 
python3.14 -m pip install av 
pip install num2words
```
## Install packages for 3d Mouse
```bash
pip install pyspacemouse
pip uninstall hid pip install --force-reinstall hidapi
sudo apt-get install libhidapi-dev
```
## Check if the mouse is connected
```bash
# On Ubuntu, you also need the udev rules for non-root access
sudo tee /etc/udev/rules.d/99-spacemouse.rules <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="256f", MODE="0666"
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="256f", MODE="0666"
EOF
sudo udevadm control --reload-rules && sudo udevadm trigger

python3 -c "import pyspacemouse; print(pyspacemouse.get_connected_devices())"
```


## Setup

have you setup realsense. For this project we update it to work with lyrical luth ros2. 
[Upgrade realsense depth camera to lyrical ros2](upgrade_realsense_cam.md)



```bash
export PYTHONPATH=~/.local/lib/python3.14/site-packages:$PYTHONPATH
```


```bash
cd ~/folding_clothes/
colcon build 
source /opt/ros/lyrical/setup.bash
source ~/realsense_ws/install/setup.bash
source ~/folding_clothes/install/setup.bash
source ~/onrobot_ws/install/setup.bash
```

# Run

## Terminal 1
```bash
colcon build 
ros2 run vla_publisher vla_wrapper
```

## Terminal 2
```bash

ros2 launch realsense2_camera rs_launch.py
```

## Terminal 3
# Åbn gripperen i ny terminal:

```bash
ros2 run onrobot_2fg7 grip --ros-args -p ip:=192.168.1.101
```

# Data Indsamling
## Terminal 1
### Udkommenteret launch fil
```bash
ros2 launch launch/launch.py
```
## Terminal 2 - Styr gripper
```bash
ros2 run robot_integration gripper_teleop
```
### Terminal 3 - Styr robot
```bash
ros2 run robot_integration robot_teleop_node --ros-args -p robot_ip:=192.168.1.101   -p max_translation_speed:=0.02 -p max_rotation_speed:=0.15   -p max_displacement:=0.10 -p max_rotation_offset:=0.4

```

## Terminal 3 - data indsamling
### Ros bag
```bash
ros2 bag record -o episodes/shirt_001_arm_r --topics /camera/camera/color/image_raw /joint_states /gripper_state /camera/camera/depth/image_rect_raw
```

# Dataprocessereing
```bash
python3 
```
## Beskær optagelser
Kør fra repo-roden. Finder alle `.mcap`-filer i `episodes/` og gemmer de beskårne filer i `~/episodes_cropped` med samme mappestruktur.
```bash
python3 datamanagement/crop_mcap.py episodes ~/episodes_cropped
```
