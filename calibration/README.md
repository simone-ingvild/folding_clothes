# Camera-to-Robot Calibration

## Status: PROVISIONAL — NOT VALIDATED FOR ROBOT MOTION

### Completed
- Established Ethernet communication with the UR5e.
- Retrieved controller-calculated Cartesian TCP poses for waypoints A–D.
- Saved the poses in `robot_cartesian_points.json`.
- Created a rigid-transform fitting script.
- Saved a provisional camera-to-robot transform.

### Current results
- Ten-point fitting RMS residual: 16.7 mm.
- Ten-point maximum leave-one-out error: 38.9 mm.
- Independent point 11 validation error: 4.0 mm.
- Independent point 12 validation error: 5.6 mm.

The two independent points are encouraging, but these results do not yet
establish sufficient accuracy for robot motion across the full workspace.

The diagnostic transform excluding points 8, 11, and 12 is currently used for
offline plan-only simulation. The resulting logged approach, grasp, lift, and
place poses have all planned successfully in the UR5e simulation. This tests
MoveIt reachability only; it does not validate the physical transform or
authorize robot execution.

### Outstanding issues
1. Verify the RealSense depth scale.
2. Confirm RGB and depth alignment and coordinate frames.
3. Verify that pixel coordinates and depth values correspond to
   the physical points represented by the robot poses.
4. Account for the gripper geometry and TCP-to-reference-point offset.
5. Refit the transform using verified measurements.
6. Validate against an independent point before using the transform
   for robot motion.

## Recording matched calibration points

Use the RealSense driver and the teach pendant only. Keep LPAP, grasp/place
pipelines, planners, and robot-control scripts stopped. Keep the camera and
workspace fixed for the entire recording session.

1. Put at least 6, preferably 10, small removable marks across the
   reachable interior of the workspace. Avoid mattress edges and poses that
   approach a singularity.
2. Keep the same TCP/reference point and tool orientation for every mark.
   Touch each mark lightly without pressing into the mattress.
3. With the TCP on a mark, read the robot pose:

   ```bash
   python3 -c "import rtde_receive; r=rtde_receive.RTDEReceiveInterface('192.168.1.101'); print(r.getActualTCPPose())"
   ```

4. Move the gripper away without moving the workspace. Record the camera
   measurement using the saved robot pose:

   ```bash
   python3 scripts/record_calibration_point.py \
     --name point_01 \
     --robot-pose X Y Z RX RY RZ \
     --output calibration/calibration_point_01.json
   ```

   A camera window opens. Click the center of the mark once. The recorder
   saves the RGB pixel, aligned depth, camera-frame 3D point, and robot TCP
   pose. Use a new name and output file for every mark.
5. Confirm that every output file contains a finite pixel, depth, camera
   point, and robot pose. Fit the transform and inspect residuals before
   enabling any robot motion.

The recorder requires the ROS environment and `ur-rtde` in the active WSL
virtual environment. The robot pose reader is read-only; do not replace it
with a movement or trajectory command.

The live stopping assessment uses the captured physical empty-table reference
at
`robot_integration/robot_integration/camera/stopping_test/physical_empty_table_depth.png`.
Pass this path through the LPAP `table_depth_path` parameter; do not substitute
the older synthetic stopping-test reference for physical camera validation.

### Camera metadata observations
The recorded metadata reports:
- RGB and depth images are not aligned.
- Depth scale is not recorded in the metadata.
- RGB and depth use different optical frames.
- The example RGB/depth timestamp difference is 72.243 ms.

The camera intrinsics in the fitting script match the recorded RGB
intrinsics, but the depth measurements and their correspondence to
the robot points have not been verified.

### Safety
The saved transform is an experimental estimate only.
Do not use it to command robot motion until independently validated.
