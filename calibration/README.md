
# Camera-to-Robot Calibration

## Status: CALIBRATION COMPLETED — OFFLINE VALIDATION COMPLETED

The camera-to-robot calibration has been established using physically recorded calibration points and evaluated through independent point checks, MoveIt reachability testing, and trajectory validation.

The calibration and unfolding pipeline are operational for offline planning. Physical positioning accuracy and autonomous unfolding have not yet been verified through ROS-controlled robot motion.

## 1. Experimental Setup

The system consists of:

- Universal Robots UR5e robotic arm.
- OnRobot 2FG7 parallel gripper with custom 3D-printed finger sleeves.
- Intel RealSense RGB-D camera mounted above the workspace.
- A 600 × 800 mm folding surface consisting of two adjacent foam mattresses, with a combined height of 60 mm.
- ROS 2 and MoveIt for robot integration and motion planning.

The mattresses provide friction to reduce garment movement during manipulation.

### Tool Reference Point

The physical calibration reference point was established between the open gripper fingers, at the intended grasping location.

The robot configuration records a TCP translation of 175 mm along the tool Z-axis:

`tcp_offset_m = [0, 0, 0.175, 0, 0, 0]`

This offset accounts for the gripper assembly and custom finger geometry.

The relationship between the configured robot TCP, the physical grasping reference point, and MoveIt's `tool0` frame must be verified before physical execution.

## 2. Camera-to-Robot Calibration

### Completed

- Established Ethernet communication with the physical UR5e.
- Retrieved controller-calculated Cartesian TCP poses.
- Recorded 12 physical camera-to-robot calibration correspondences.
- Saved camera observations and corresponding robot poses.
- Implemented rigid-transform fitting.
- Generated camera-to-robot transformation matrices.
- Evaluated calibration residuals and independent validation points.
- Tested calibration targets using MoveIt.

Calibration data is stored in:

- `calibration/calibration_point_01.json` through `calibration_point_12.json`
- `calibration/robot_cartesian_points.json`
- `calibration/camera_to_robot_calibration.json`
- `calibration/camera_to_robot_estimate.json`
- `calibration/camera_to_robot_diagnostic_excluding.json`

### Calibration Accuracy

| Metric | Result |
|---|---:|
| Calibration points used for primary fit | 10 |
| RMS fitting residual | 16.7 mm |
| Maximum leave-one-out residual | 38.9 mm |
| Independent validation point 11 | 4.0 mm |
| Independent validation point 12 | 5.6 mm |

The independent validation points demonstrate substantially smaller errors than the maximum leave-one-out residual.

These measurements evaluate the fitted transformation but do not independently establish physical robot positioning accuracy throughout the complete workspace.

### Transformation Configuration

The primary calibration file defines a transformation from `camera_color_optical_frame` to the robot's `base` frame.

The unfolding planner publishes target poses in `base_link`.

The distinction between `base` and `base_link`, including the previously identified 180-degree rotation around Z, must be consistently handled throughout the pipeline.

The diagnostic transformation excluding points 8, 11, and 12 has been used for offline unfolding planning.

## 3. MoveIt Calibration Validation

The recorded calibration targets have been evaluated through MoveIt.

Completed work includes:

- Testing calibration-point reachability.
- Planning trajectories to the recorded calibration targets.
- Evaluating robot joint configurations.
- Checking planned trajectory samples against MoveIt's state-validity service.

### Results

- All 12 calibration targets were successfully planned sequentially.
- 892 trajectory samples were checked.
- 892/892 sampled states were valid.

These results establish reachability and sampled-state validity within the configured MoveIt robot model.

They do not establish physical TCP accuracy or continuous-motion clearance.

## 4. Autonomous Unfolding Pipeline

The offline unfolding pipeline consists of:

1. RGB-D image acquisition.
2. T-shirt segmentation.
3. Grasp-point and placement-point selection.
4. Camera-to-robot coordinate transformation.
5. Generation of approach, grasp, lift, and placement poses.
6. MoveIt trajectory planning.
7. Offline trajectory validation and analysis.

### Motion Planning

The unfolding planner generates five sequential motion stages:

1. Approach
2. Grasp
3. Lift
4. Elevated transit
5. Place

Each trajectory is planned from the endpoint of the preceding trajectory.

The planner currently uses:

- OMPL motion planning.
- RRTConnect.
- Maximum velocity scaling factor: 0.05.
- Maximum acceleration scaling factor: 0.05.
- A validated offline reference joint configuration.

The generated trajectories are saved to:

`results/unfolding_sequence/combined_trajectory.csv`

Trajectory execution is deliberately disabled.

### Offline Validation Results

| Test | Result |
|---|---|
| Baseline unfolding sequence | 5/5 stages planned |
| Baseline sampled-state validation | 173–174 valid samples |
| Grasp X +50 mm | 168/168 valid samples |
| Place Y +50 mm | 153/153 valid samples |
| Place Y -25 mm | 198/198 valid samples |
| Place Y -50 mm | Elevated transit planning failed |
| Combined grasp X -50 mm and place Y -50 mm | Elevated transit planning failed |

The failed elevated-transit cases identify limitations of the tested motion-planning configuration. They do not establish that the corresponding surface placement points are physically unreachable.

All successful cases passed sampled-state validity checks.

These tests do not guarantee collision-free continuous motion or physical clearance around the gripper and workspace.

## 5. Robot and Gripper Integration

### UR5e

Completed:

- Established ROS 2 communication with the physical robot.
- Retrieved physical robot joint states.
- Implemented a ROS 2 joint trajectory publisher.
- Implemented MoveIt trajectory generation and export.
- Verified trajectory planning using mock hardware.

Existing controller implementation:

`robot_integration/robot_integration/robot/ur_controller.py`

Physical robot motion has previously been performed through manual control and taught waypoints.

Autonomous robot-arm motion commanded through ROS 2 has not yet been verified.

### OnRobot 2FG7

Completed:

- Implemented ROS 2 gripper control through the `/grip` service.
- Implemented opening, closing, and configurable-width commands.
- Implemented force and speed parameter validation.
- Successfully operated the physical gripper through ROS 2.

Existing implementations:

- `robot_integration/robot_integration/robot/gripper_controller.py`
- `robot_integration/robot_integration/robot/gripper_test.py`

The gripper interface is available for integration with the unfolding execution sequence.

The configured gripper widths and physical clearance should be checked against the custom finger sleeves before autonomous manipulation.

## 6. Remaining Integration Work

The remaining tasks are focused on preparing and validating physical execution rather than repeating the completed offline planning experiments.

### Coordinate Frames and Tool Geometry

- Confirm the coordinate-frame convention of the diagnostic calibration transformation.
- Ensure consistent conversion between `base` and `base_link`.
- Verify whether the camera-to-robot transformation already incorporates the physical grasp reference point.
- Confirm the relationship between the 175 mm configured TCP offset and MoveIt's `tool0` frame.
- Avoid applying the TCP offset twice.

### Camera Calibration Verification

- Confirm RealSense depth scale and RGB-depth alignment.
- Verify that the 3D camera points correspond to the intended physical grasping locations.
- Evaluate physical positioning accuracy at representative workspace points.

Earlier camera metadata indicated unaligned RGB/depth images, different optical frames, an unrecorded depth scale, and an example timestamp difference of 72.243 ms. These observations should be checked against the current camera pipeline before physical execution.

### Physical Motion Integration

- Verify the trajectory controller used by the physical UR5e.
- Implement an explicitly enabled trajectory-execution interface.
- Verify the physical robot's starting joint configuration before motion.
- Monitor execution feedback and handle failures.
- Coordinate arm movement with gripper commands.
- Verify mattress clearance and gripper geometry.
- Validate the complete motion sequence under supervised conditions.

## 7. Physical Testing Status

The following have been physically demonstrated:

- Robot communication and joint-state retrieval.
- Camera calibration data collection.
- Manual robot positioning.
- Waypoint-based folding using manually taught positions.
- ROS 2 control of the OnRobot 2FG7 gripper.

The following have not yet been demonstrated:

- Autonomous UR5e arm motion commanded through the unfolding ROS 2 pipeline.
- Physical execution of the complete five-stage unfolding sequence.
- Autonomous grasping and unfolding of a crumpled T-shirt.

## 8. Recording Additional Calibration Points

Additional calibration points are not currently required solely to repeat the completed calibration procedure.

If physical verification identifies systematic positioning errors, additional points may be collected using the existing recording procedure.

1. Keep the camera and workspace fixed.
2. Use a consistent TCP and tool orientation.
3. Position the physical grasp reference point at a marked location.
4. Read the robot TCP pose:

   ```bash
   python3 -c "import rtde_receive; r=rtde_receive.RTDEReceiveInterface('192.168.1.101'); print(r.getActualTCPPose())"
   ```

5. Move the robot away and record the corresponding camera observation:

   ```bash
   python3 scripts/record_calibration_point.py \
     --name point_13 \
     --robot-pose X Y Z RX RY RZ \
     --output calibration/calibration_point_13.json
   ```

6. Verify the recorded measurements and evaluate the resulting calibration.

The existing calibration dataset should be preserved for comparison.

## 9. Safety and Execution Restrictions

The current unfolding planner is intended for offline trajectory generation and validation.

No physical robot motion should be initiated solely on the basis of successful MoveIt planning.

Before enabling autonomous execution:

- Verify the camera-to-robot coordinate transformation.
- Verify the TCP and gripper reference frames.
- Confirm the physical starting configuration.
- Validate the physical workspace and collision geometry.
- Confirm the active trajectory controller.
- Ensure appropriate robot safety settings and emergency-stop access.
- Perform initial movements under direct supervision.

The first physical tests should verify positioning and clearance before attempting garment manipulation.

## 10. Current Project Status

Camera-to-robot calibration has been recorded and evaluated.

The offline unfolding pipeline can generate complete MoveIt trajectories, and successful trajectories have passed sampled-state validation.

The physical gripper-control interface has been demonstrated.

The next development phase is to verify coordinate-frame consistency and tool geometry, integrate monitored ROS 2 trajectory execution, and conduct supervised physical unfolding tests.

**Current status: Offline unfolding planning and sampled-state validation completed. Physical autonomous unfolding pending.**
