# VLA ROS 2

## Install packages for SMOLV VLA
```bash
pip install 'lerobot[dataset]'
python3.14 -m pip install torch torchvision huggingface_hub transformers datasets einops safetensors 
python3.14 -m pip install lerobot 
python3.14 -m pip install av 
pip install num2words
```

## Setup

have you setup realsense. For this project we update it to work with lyrical luth ros2. 
[Upgrade realsense depth camera to lyrical ros2](upgrade_realsense_cam.md)



```bash
export PYTHONPATH=~/.local/lib/python3.14/site-packages:$PYTHONPATH
```


```bash
cd perception_ws/
colcon build 
source /opt/ros/lyrical/setup.bash
source ~/realsense_ws/install/setup.bash
source ~/folding_clothes/perception_ws/install/setup.bash
```

## Run

### Terminal 1
```bash
colcon build 
ros2 run vla_publisher vla_wrapper
```

### Terminal 2
```bash
ros2 launch realsense2_camera rs_launch.py
```