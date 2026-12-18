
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
 LPAP Grasp Heatmap
         |
         v
 Weighted RGB-D Grasp Selection
 (original LPAP fallback)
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

An unfolding stop-condition module evaluates garment-mask solidity and depth-based height variation and publishes an informational status. The grasp selector uses aligned depth when valid RGB/depth frames are available; the original LPAP-based selection remains the fallback. The 3D conversion and TF2 steps are separate from the 2D grasp publisher.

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
│       │   ├── grasp_selection.py
│       │   ├── grasp_evaluation/
│       │   ├── test_grasp_selection.py
│       │   ├── test_lpap_publisher_offline.py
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
| YOLO garment segmentation | Tested with live RealSense input |
| Original LPAP grasp-point prediction | Tested with live RealSense input |
| Weighted RGB-D grasp selection | Evaluated offline; integrated into the publisher and tested with mocked callbacks; updated live publisher test pending |
| Grasp-selection fallback when depth is unavailable | Tested with mocked publisher callbacks |
| Unfolding stop condition | Tested with live RealSense input and recorded RGB-D cases |
| Pixel-to-3D conversion | Tested with synthetic calibration |
| RGB/depth timestamp matching | Tested offline |
| Camera-frame grasp-point publication | Tested offline |
| Camera-to-robot TF2 transformation | Implemented; physical validation pending |
| UR5e and MoveIt control | Implemented; integrated operation not established |
| OnRobot gripper control | Implemented; integrated operation not established |
| Waypoint-based folding sequence | Experimental |
| SmolVLA integration | Experimental |
| Automated grasp-point quality evaluation | Completed offline comparison of three grasp-selection approaches |
| End-to-end autonomous folding | Not yet implemented |

The live tests of the original LPAP publisher and stopping condition do **not** constitute a live test of the newly integrated weighted RGB-D grasp selector. The latter remains to be verified with a connected camera.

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

python3 robot_integration/robot_integration/camera/lpap_grasp_publisher.py
```

This performs garment segmentation, predicts a grasp pixel using weighted RGB-D scoring when valid aligned depth is available (otherwise falling back to the original selection method), and publishes the unfolding status. The updated RGB-D selection path has been tested offline but not yet confirmed with a live camera.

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
### Perception Interface for VLA and Robot Control

The following ROS 2 outputs form the perception handover interface. The VLA team can subscribe to these topics without modifying the grasp-selection algorithm.

**Grasp coordinates:** `/folding/grasp_pixel` publishes `geometry_msgs/PointStamped`, with `point.x` representing horizontal image coordinate `u` (pixels), `point.y` representing vertical image coordinate `v` (pixels), and `point.z` set to `0.0`. **This is a 2D image coordinate, not a 3D robot pose.** A grasp pixel is not published for a frame where no garment is detected. Consumers should not assume that the most recently received pixel remains valid indefinitely.

The separate `grasp_point_pipeline.py` uses aligned depth and camera intrinsics to produce `/folding/grasp_point_camera` in camera-frame 3D coordinates. It can publish `/folding/grasp_point` in the robot frame only if a valid TF2 camera-to-`base_link` transform is available. Physical camera-to-robot calibration and robot-frame validation are still pending. A 3D point alone does not specify the end-effector orientation or a complete executable grasp pose.

**Unfolding status:** `/folding/unfolding_status` publishes `std_msgs/String` with one of these values:

| Value | Meaning |
|---|---|
| `INVALID` | The current frame cannot be reliably evaluated (for example, required depth or table-reference information is unavailable). |
| `CONTINUE` | The garment does not meet the stopping criteria. |
| `STOP_CANDIDATE` | The stopping criteria are met, but the required five consecutive valid observations have not yet accumulated. |
| `STOP` | The criteria have been met for five consecutive valid observations. |

The stopping criteria use garment-mask solidity (default threshold `0.93`) and depth-derived height spread (default maximum `20 mm`). The status is **informational**: `STOP` does not automatically suppress grasp publication or command the robot to stop.

**Data and timing requirements:** The weighted RGB-D selector requires depth aligned to the RGB image, matching image dimensions, and RGB/depth timestamps within `0.15 s`. If these conditions are not met, the publisher uses its original LPAP-based grasp selection. The unfolding stop condition additionally needs a compatible empty-table depth reference. The grasp selector can use valid depth even if that reference is unavailable, but unfolding status may then be `INVALID`.

**Integration boundary:** Perception supplies grasp locations and unfolding assessment. The downstream VLA/robot-control system is responsible for deciding when to grasp or stop, ensuring fresh data, validating coordinate frames and camera calibration, planning robot motion, and executing grasps. No end-to-end integration is claimed yet.

## Testing and Validation

**Live RealSense tests (original perception pipeline):**

- YOLO segmentation and LPAP grasp prediction were exercised on flat and crumpled T-shirts using the connected camera.
- The unfolding stopping condition was exercised on a partially folded hem and an unfolded garment. An unfolded garment reached `STOP` after five consecutive qualifying observations; refolding returned the status to `CONTINUE`.

**Offline perception tests:**

- RGB-D image replay, ROS 2 message publication, YOLO and LPAP inference, and unfolding assessments on five recorded garment configurations.
- Pixel-to-3D projection with synthetic camera parameters, timestamp matching, depth-range validation, grasp expiration, and unavailable TF2 handling.
- Weighted RGB-D grasp selection compared against original LPAP and RGB-only weighting on 48 manually assessed images. Mean suitability scores were `1.729` (weighted RGB-D), `1.625` (original LPAP), and `1.646` (weighted RGB).
- Five unit tests of grasp-selection behavior and two mocked publisher callback tests covering weighted RGB-D selection and the no-depth fallback.

**Remaining perception validation:** Run the updated `lpap_grasp_publisher.py` with the connected RealSense camera and verify that valid aligned depth triggers weighted RGB-D selection, the grasp pixel and unfolding status publish correctly, and the fallback remains functional when depth is unavailable.

These tests do not demonstrate physical robot grasping, unfolding, or folding, nor do they validate the full VLA-to-robot integration.

## Known Limitations

- **Camera calibration:** Synthetic camera intrinsics are used in offline tests. Resulting 3D coordinates are not physically calibrated.
- **Depth alignment:** The grasp pipeline requires depth aligned to the RGB image. Some existing recordings and the documented camera configuration use unaligned depth.
- **Depth scale:** The current 16-bit depth conversion assumes millimetres; the actual camera depth scale must be verified.
- **Camera-to-robot calibration:** The physical transformation between the camera and robot base has not yet been validated.
- **Inference latency:** LPAP inference introduces processing delay, which must be considered before physical manipulation.
- **Updated RGB-D publisher:** The weighted RGB-D selection path has not yet been validated with live camera input.
- **Stop-condition reference:** The stopping assessment requires an empty-table depth reference compatible with the current aligned depth image.
- **System integration:** Perception, VLA, and robot-control components are not yet connected into a complete autonomous system.
- **Validation:** Physical end-to-end unfolding and folding have not yet been demonstrated.

Offline-generated grasp coordinates must not be used directly for physical robot execution without validated camera calibration, coordinate transformations, and appropriate safety checks.

## Additional Documentation

- [`CAMERA_SETUP.md`](CAMERA_SETUP.md) — RealSense camera setup and configuration.
- [`perception_ws/README.md`](perception_ws/README.md) — VLA-related installation and execution notes.
- [`robot_integration/guide.txt`](robot_integration/guide.txt) — UR5e, MoveIt, and gripper setup instructions.

These documents describe development-specific configurations and may require adaptation to other systems.

## Project Status

**Current phase: Implementation, evaluation, and integration.**

The offline perception pipeline is operational. Ongoing work focuses on grasp-point evaluation, VLA and robot-control development, physical calibration, and integrating the individual components into a functioning autonomous folding system.
The original LPAP perception pipeline and unfolding stop condition have been tested with live camera input. Weighted RGB-D grasp selection has been evaluated and integrated into the publisher, with live validation of that updated path remaining. Ongoing work includes physical calibration and integration with VLA and robot control to enable autonomous unfolding and folding.
