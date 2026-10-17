# Camera-to-Robot Calibration

## Status: PROVISIONAL — NOT VALIDATED FOR ROBOT MOTION

### Completed
- Established Ethernet communication with the UR5e.
- Retrieved controller-calculated Cartesian TCP poses for waypoints A–D.
- Saved the poses in `robot_cartesian_points.json`.
- Created a rigid-transform fitting script.
- Saved a provisional camera-to-robot transform.

### Current results
- Fitting RMS residual: 14.3 mm.
- Leave-one-out RMS error: 34.8 mm.

These results do not establish sufficient accuracy for robot motion.

### Outstanding issues
1. Verify the RealSense depth scale.
2. Confirm RGB and depth alignment and coordinate frames.
3. Verify that pixel coordinates and depth values correspond to
   the physical points represented by the robot poses.
4. Account for the gripper geometry and TCP-to-reference-point offset.
5. Refit the transform using verified measurements.
6. Validate against an independent point before using the transform
   for robot motion.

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
