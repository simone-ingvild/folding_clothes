# Intel RealSense D415 — Windows + WSL + ROS 2 setup

This guide documents the camera setup tested for the folding-clothes project on the Windows laptop running WSL (Ubuntu 26.04) and ROS 2 Lyrical.

**Working configuration:** RealSense D415, RGB **640 × 480 @ 15 FPS**, depth **640 × 480 @ 15 FPS**. ROS topics:
- `/camera/camera/color/image_raw`
- `/camera/camera/depth/image_rect_raw`

## 1. Plug in the camera

Connect the D415 to the laptop via USB. Use the same USB port where possible. Keep the camera mounted over the folding workspace.

## 2. Open Windows PowerShell as Administrator

On Windows, search for **PowerShell**, right-click it, and select **Run as administrator**. This is **Windows PowerShell**, not the WSL terminal in VS Code.

List USB devices:

```powershell
& "C:\Program Files\usbipd-win\usbipd.exe" list
```

Find the line for `Intel(R) RealSense(TM) Depth Camera 415`. On the tested machine, its BUSID was **`2-6`**, but **check the current BUSID** each time.

If its state is `Not shared`, run (substitute the current BUSID if different):

```powershell
& "C:\Program Files\usbipd-win\usbipd.exe" bind --busid 2-6
```

Attach it to WSL:

```powershell
& "C:\Program Files\usbipd-win\usbipd.exe" attach --wsl --busid 2-6
```

Binding is usually a one-time step for a given device/port; attaching may need to be repeated after restarting Windows or WSL or unplugging the camera. Leave WSL running while attaching.

## 3. Check the camera inside WSL

In VS Code, use the existing **`workspace`** terminal (WSL Ubuntu), and run:

```bash
lsusb
```

Expected camera entry resembles:

```text
ID 8086:0ad3 Intel Corp. RealSense D415
```

If the camera is absent, repeat step 2 and check the BUSID and attachment state in Administrator PowerShell.

## 4. Start the RealSense ROS 2 driver

In the existing **`realsense driver`** terminal in VS Code (WSL), run:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
ros2 launch realsense2_camera rs_launch.py \
  enable_color:=true \
  enable_depth:=true \
  rgb_camera.color_profile:=640,480,15 \
  depth_module.depth_profile:=640,480,15 \
  align_depth.enable:=false \
  enable_sync:=false \
  pointcloud.enable:=false
```

Wait for `RealSense Node Is Up!` and messages confirming RGB8 and Z16 streams at 640 × 480, 15 FPS. **Keep this terminal running.**

Depth-to-color alignment is deliberately disabled in this known-working configuration. The RGB and depth images are not guaranteed to correspond pixel-for-pixel.

Configuration required for 3D grasp estimation: The grasp_point_pipeline.py node subscribes to /camera/camera/aligned_depth_to_color/image_raw and requires depth aligned to the RGB image. When testing this pipeline with the physical camera, launch the RealSense driver with align_depth.enable:=true instead of false. This configuration has not yet been verified on the hardware. Keep the known-working configuration above for troubleshooting.

## 5. Verify both streams

In the existing **`workspace`** terminal, source ROS if necessary:

```bash
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
```

Check each stream separately; press **Ctrl+C** after a few reported rates:

```bash
ros2 topic hz /camera/camera/color/image_raw
ros2 topic hz /camera/camera/depth/image_rect_raw
```

Expected: approximately **15 Hz** for both. The observed working rates were around 14–15 Hz.

## 6. Open the camera preview

The tested preview script was created at `/tmp/camera_preview.py`. If it still exists, run from **`workspace`**:

```bash
python3 /tmp/camera_preview.py
```

It opens **`RGB - Workspace`** and **`Depth - Workspace`** windows. Press **Q** while a preview window is focused to close them.

**Important:** `/tmp` is temporary and may be cleared by a WSL restart. To make the preview reproducible, save a copy of the working script in the repository, for example `scripts/camera_preview.py`, and change the launch command to `python3 scripts/camera_preview.py`. The script needs `rclpy`, `sensor_msgs`, `numpy`, and `cv2`.

## 7. Stopping and restarting

1. Close the preview with **Q**.
2. Stop the camera driver with **Ctrl+C** in `realsense driver`.
3. If needed, detach the camera in Administrator PowerShell:

   ```powershell
   & "C:\Program Files\usbipd-win\usbipd.exe" detach --busid 2-6
   ```

   Check the BUSID again if the device has moved.

Next time, begin at step 1 and attach again if necessary. You do **not** normally need to reinstall ROS packages or usbipd-win.

## Troubleshooting

**PowerShell says device not found:** Run `usbipd.exe list` again and use the current BUSID. Verify the USB cable and connection.

**`lsusb` does not show D415:** Check that WSL is running and the USB device is attached with `usbipd.exe attach --wsl --busid ...`.

**ROS launch cannot find `realsense2_camera`:** Verify ROS 2 Lyrical is sourced and the RealSense ROS packages are installed. These packages were installed during the original setup.

**Permission denied on `/dev/video*`:** The WSL user `simone` was added to the `video` group during initial setup. A fresh WSL login may be needed after group changes.

**No images / `Frames didn't arrive within 5 seconds`:** Check both topic rates and the RealSense driver output. USB passthrough previously stalled under WSL, especially when using higher bandwidth settings. Keep the working 640 × 480 @ 15 FPS profiles. If necessary, stop the driver and reattach the camera from Windows.

**Driver cannot be stopped, even with `kill -9`:** A previous USB passthrough failure left the driver blocked in kernel I/O (`usb_poison_urb`). As a **last resort**, close important WSL work and run `wsl --shutdown` in Windows PowerShell, then restart WSL and repeat the attachment and launch steps. **Warning:** this terminates WSL processes and may close VS Code WSL terminals, including ROS mock-driver/MoveIt processes.

**No preview window:** Verify `DISPLAY`/WSL graphical support and check that `ros2 topic hz` receives frames. The preview requires OpenCV GUI support.

## Tested hardware/software

- Camera: Intel RealSense D415 (USB device ID `8086:0ad3`)
- Windows USB passthrough: `usbipd-win` 5.3.0
- WSL: Ubuntu 26.04
- ROS: ROS 2 Lyrical, `realsense2_camera` and `realsense2_camera_msgs`
- OpenCV: 4.10
- ROS camera output: RGB8 and Z16, 640 × 480 at 15 FPS

This guide covers camera connectivity and preview only. It does **not** establish RGB-depth alignment, camera intrinsics/extrinsics, camera-to-robot calibration, or a garment-detection pipeline.
