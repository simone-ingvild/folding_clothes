# UR5e MoveIt + Gazebo Setup

Quick setup commands for **ROS 2 Lyrical**, **MoveIt 2**, and **UR5e Gazebo simulation**.

## 1. Python MoveIt Config Utilities

```bash
pip install moveit_configs_utils
```

## 2. Install MoveIt

```bash
sudo apt update
sudo apt install ros-lyrical-moveit
```

Check/search available MoveIt packages:

```bash
apt search ros-lyrical-moveit.py
```

Install the Python MoveIt bindings:

```bash
sudo apt install ros-lyrical-moveit-py
```

## 3. Install UR MoveIt Configuration

```bash
sudo apt install ros-lyrical-ur-moveit-config
```

## 4. Install Universal Robots Packages

```bash
sudo apt update
sudo apt install ros-lyrical-ur
```

## 5. Install UR Gazebo Simulation

```bash
sudo apt install ros-lyrical-ur-simulation-gz
```

## 6. Install ROS ↔ Gazebo Integration

```bash
sudo apt update
sudo apt install ros-lyrical-ros-gz
```

## 7. Launch UR5e Simulation + MoveIt

```bash
QT_ENABLE_HIGHDPI_SCALING=0 ros2 launch ur_simulation_gz ur_sim_moveit.launch.py ur_type:=ur5e
```

### Source ROS

If ROS 2 is not already sourced:

```bash
source /opt/ros/lyrical/setup.bash
```

Then launch:

```bash
QT_ENABLE_HIGHDPI_SCALING=0 ros2 launch ur_simulation_gz ur_sim_moveit.launch.py ur_type:=ur5e
```