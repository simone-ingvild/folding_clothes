# Automating the Folding of Clothes

A robotics project investigating autonomous T-shirt unfolding and folding using a single robotic arm, RGB-D computer vision, and learning-based manipulation.

## Project Overview

Clothing manipulation remains a challenging problem in robotics due to the deformable nature of fabric. Unlike rigid objects, garments can take on many different configurations, making perception, grasp selection, manipulation, and folding difficult to generalize.

This project aims to develop a system capable of unfolding and folding T-shirts using a Universal Robots UR5e robotic arm equipped with an OnRobot 2FG7 gripper and an Intel RealSense D415 RGB-D camera.

The project investigates two complementary approaches:

- **Perception-based unfolding:** YOLO garment segmentation, LPAP grasp-point prediction, depth-based 3D localization, and an unfolding stop condition.
- **Learning-based manipulation:** Exploration of vision-language-action (VLA) models, alongside MoveIt-based robot control and waypoint-based folding.

The long-term objective is to integrate perception, manipulation, and robot control into an autonomous single-arm folding system.

## Hardware and Software

| Component | Technology |
|---|---|
| Robot | Universal Robots UR5e |
| Gripper | OnRobot 2FG7 |
| Camera | Intel RealSense D415 |
| Robotics framework | ROS 2 |
| Programming language | Python |
| Computer vision | OpenCV, YOLO |
| Grasp-point prediction | LPAP |
| Motion planning | MoveIt 2 |
| Learning-based manipulation | LeRobot / SmolVLA |
| Coordinate transformations | TF2 |

Development has primarily used ROS 2 Lyrical on Ubuntu 26.04 under WSL.

## System Architecture

The repository currently contains separate perception, robot-control, and VLA development paths.

### Perception and Grasp-Point Pipeline

```text
RealSense RGB-D Camera
         |
         v
   YOLO Segmentation
         |
         v
 LPAP Grasp Prediction
         |
         v
   2D Grasp Pixel
         |
         v
 Depth + Camera Intrinsics
         |
         v
 Camera-Frame 3D Point
         |
         v
   TF2 Transformation
         |
         v
 Robot-Frame Grasp Point
```

An unfolding stop-condition module also evaluates garment geometry and depth measurements to determine whether unfolding should continue.

The pipeline publishes grasp-point coordinates through ROS 2. However, the robot-control components do not yet consume these outputs to execute autonomous grasps.

### Robot Control and VLA

The repository also contains:

- UR5e joint trajectory control.
- MoveIt-based motion planning and execution.
- OnRobot 2FG7 gripper control.
- An experimental waypoint-based T-shirt folding sequence.
- A separate SmolVLA-based ROS 2 package that processes images, robot states, and language instructions to generate manipulation actions.

These components are under development and are not yet integrated into a complete autonomous unfolding and folding workflow.

## Repository Structure

```text
folding_clothes/
├── README.md
├── CAMERA_SETUP.md
├── capture_rgbd.py
├── dataset/
├── test_frames/
├── robot_integration/
│   ├── package.xml
│   ├── setup.py
│   └── robot_integration/
│       ├── camera/
│       │   ├── stopping_test/
│       │   ├── offline_camera_publisher.py
│       │   ├── lpap_grasp_publisher.py
│       │   ├── grasp_point_pipeline.py
│       │   ├── pixel_to_3d.py
│       │   └── unfolding_stop_condition.py
│       └── robot/
│           ├── ur_controller.py
│           ├── ur_controller_moveit.py
│           ├── moveit_test.py
│           └── gripper_controller.py
└── perception_ws/
    ├── README.md
    └── src/
        └── vla_publisher/
```

`robot_integration/` contains the perception, grasp-point processing, and robot-control implementations.

`perception_ws/` contains the experimental VLA integration.

`dataset/` contains recorded RGB-D data and capture metadata. The depth recordings in this directory are not aligned to the RGB images and should not be used directly with the current grasp-point pipeline without additional processing.

## Current Implementation Status

| Component | Status |
|---|---|
| Offline RGB-D image replay | Implemented and tested |
| YOLO garment segmentation | Implemented and tested offline |
| LPAP grasp-point prediction | Implemented and tested offline |
| Unfolding stop condition | Implemented and tested offline |
| Pixel-to-3D conversion | Implemented and tested with synthetic calibration |
| RGB/depth timestamp matching | Implemented and tested offline |
| Camera-frame grasp-point publication | Implemented and tested offline |
| Camera-to-robot TF2 transformation | Implemented; physical validation pending |
| UR5e and MoveIt control | Implemented; integrated operation not established |
| OnRobot gripper control | Implemented; integrated operation not established |
| Waypoint-based folding sequence | Experimental |
| SmolVLA integration | Experimental |
| Automated grasp-point quality evaluation | In development |
| End-to-end autonomous folding | Not yet implemented |

These statuses distinguish functionality verified during offline development from code that exists but has not been validated as part of the complete system.

## Offline Perception Testing

The perception pipeline can be tested without a physical camera or robot using saved RGB-D images.

### Available Test Data

Recorded test cases are located in:

`robot_integration/robot_integration/camera/stopping_test/`

The offline publisher supports five RGB-D configurations:

| Test case | Garment configuration |
|---|---|
| `09_flat` | Flat T-shirt |
| `10_crumpled` | Crumpled T-shirt |
| `12_partial` | Partially unfolded T-shirt |
| `14_hidden_fold` | T-shirt with a hidden fold |
| `16_sleeve_on_top` | T-shirt with a sleeve folded over |

### Running the Offline Pipeline

The following commands reflect the development environment used for offline testing. They assume that ROS 2 Lyrical, the required Python dependencies, and the local workspaces have already been configured.

Open three separate WSL terminals.

**Terminal 1 — Offline RGB-D publisher**

From the repository root:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
source ~/ros2_ws/lpap_venv/bin/activate

python3 robot_integration/robot_integration/camera/offline_camera_publisher.py \
  --ros-args \
  -p test_case:=09_flat \
  -p publish_period_sec:=0.2 \
  -p synthetic_camera_info:=true
```

This replays the selected RGB-D image pair and publishes synthetic camera calibration for offline software testing.

**Terminal 2 — YOLO and LPAP**

From the repository root:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
source ~/ros2_ws/lpap_venv/bin/activate

python3 robot_integration/robot_integration/camera/lpap_grasp_publisher.py \
  --ros-args \
  -p table_depth_path:=/mnt/c/Users/simon/Documents/EIRT/folding_clothes/robot_integration/robot_integration/camera/stopping_test/physical_empty_table_depth.png \
  -p max_rgb_depth_difference_sec:=1.0
```

This performs garment segmentation, predicts a grasp pixel, and publishes the unfolding status.
The physical empty-table depth reference is required for live stopping
assessment. The one-second timestamp tolerance accommodates CPU inference
latency; downstream latest-depth fallback remains disabled by default.

**Terminal 3 — 3D Grasp-Point Pipeline**

From the repository root:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
source ~/ros2_ws/lpap_venv/bin/activate

python3 robot_integration/robot_integration/camera/grasp_point_pipeline.py \
  --ros-args \
  -p min_depth_m:=0.1 \
  -p max_depth_m:=3.0 \
  -p max_grasp_age_sec:=1.0 \
  -p depth_history_sec:=5.0
```

To inspect the resulting camera-frame grasp point, use a fourth terminal with the ROS 2 environment sourced:

```bash
ros2 topic echo /folding/grasp_point_camera
```

The robot-frame topic `/folding/grasp_point` requires a valid TF2 transformation between the camera frame and `base_link`. Without that transformation, camera-frame publication can succeed while robot-frame publication remains unavailable.

### Plan-only UR5e simulation

The UR5e Gazebo/MoveIt simulation can validate transformed approach, grasp,
lift, and place poses without executing a trajectory:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
QT_ENABLE_HIGHDPI_SCALING=0 ros2 launch ur_simulation_gz ur_sim_moveit.launch.py ur_type:=ur5e
```

In another terminal, start the plan-only node:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
source ~/ros2_ws/lpap_venv/bin/activate
python3 scripts/moveit_plan_only.py
```

To replay the latest logged transformed plan without a camera or perception
nodes, run this temporary publisher:

```bash
python3 scripts/replay_logged_plan.py
```

Success is reported separately for approach, grasp, lift, and place. The
plan-only node never executes trajectories. The camera-to-robot transform
remains provisional, so successful simulation planning does not authorize
physical robot motion.

### Main ROS 2 Topics

| Topic | Message type | Purpose |
|---|---|---|
| `/camera/camera/color/image_raw` | `sensor_msgs/Image` | RGB input |
| `/camera/camera/aligned_depth_to_color/image_raw` | `sensor_msgs/Image` | Aligned depth input |
| `/camera/camera/color/camera_info` | `sensor_msgs/CameraInfo` | Camera calibration |
| `/folding/grasp_pixel` | `geometry_msgs/PointStamped` | Predicted 2D grasp pixel |
| `/folding/unfolding_status` | `std_msgs/String` | Unfolding assessment |
| `/folding/grasp_point_camera` | `geometry_msgs/PointStamped` | Camera-frame 3D grasp point |
| `/folding/grasp_point` | `geometry_msgs/PointStamped` | Robot-frame 3D grasp point |

## Testing and Validation

Offline testing has covered:

- RGB-D image replay and ROS 2 message publication.
- YOLO and LPAP inference on recorded garment images.
- Unfolding stop-condition behavior across five garment configurations.
- Pixel-to-3D projection using synthetic camera parameters.
- RGB/depth timestamp matching.
- Depth-range validation and rejection of invalid measurements.
- Pending grasp expiration and handling of unavailable TF2 transforms.

These tests establish the operation of individual perception components under offline conditions. They do not demonstrate successful physical grasping, unfolding, or folding.

## Known Limitations

- **Camera calibration:** Synthetic camera intrinsics are used in offline tests. Resulting 3D coordinates are not physically calibrated.
- **Depth alignment:** The grasp pipeline requires depth aligned to the RGB image. Some existing recordings and the documented camera configuration use unaligned depth.
- **Depth scale:** The current 16-bit depth conversion assumes millimetres; the actual camera depth scale must be verified.
- **Camera-to-robot calibration:** The physical transformation between the camera and robot base has not yet been validated.
- **Inference latency:** LPAP inference introduces processing delay, which must be considered before physical manipulation.
- **System integration:** Perception, VLA, and robot-control components are not yet connected into a complete autonomous system.
- **Validation:** Physical end-to-end unfolding and folding have not yet been demonstrated.
- **Plan-only simulation:** Logged transformed approach, grasp, lift, and place poses have successfully planned in the UR5e simulation; no trajectory execution has been enabled.

Offline-generated grasp coordinates must not be used directly for physical robot execution without validated camera calibration, coordinate transformations, and appropriate safety checks.

## Additional Documentation

- [`CAMERA_SETUP.md`](CAMERA_SETUP.md) — RealSense camera setup and configuration.
- [`perception_ws/README.md`](perception_ws/README.md) — VLA-related installation and execution notes.
- [`robot_integration/guide.txt`](robot_integration/guide.txt) — UR5e, MoveIt, and gripper setup instructions.

These documents describe development-specific configurations and may require adaptation to other systems.

## Project Status

**Current phase: Implementation, evaluation, and integration.**

The offline perception pipeline is operational. Ongoing work focuses on grasp-point evaluation, VLA and robot-control development, physical calibration, and integrating the individual components into a functioning autonomous folding system.