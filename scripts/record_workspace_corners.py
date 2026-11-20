import json
from pathlib import Path

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "calibration" / "workspace_corners.json"
WINDOW = "Workspace corners: click TL, TR, BR, BL"


class WorkspaceCornerRecorder(Node):
    def __init__(self):
        super().__init__("workspace_corner_recorder")
        self.bridge = CvBridge()
        self.image = None
        self.frame_id = None
        self.stamp = None
        self.corners = []
        self.subscription = self.create_subscription(
            Image,
            "/camera/camera/color/image_raw",
            self.image_callback,
            10,
        )
        self.timer = self.create_timer(0.03, self.display)
        self.get_logger().info(
            "Click corners in order: top-left, top-right, "
            "bottom-right, bottom-left."
        )

    def image_callback(self, message):
        try:
            self.image = self.bridge.imgmsg_to_cv2(
                message,
                desired_encoding="bgr8",
            )
            self.frame_id = message.header.frame_id
            self.stamp = message.header.stamp
        except Exception as exc:
            self.get_logger().error(f"Image conversion failed: {exc}")

    def display(self):
        if self.image is None:
            return

        view = self.image.copy()
        labels = ("TL", "TR", "BR", "BL")
        for index, (x, y) in enumerate(self.corners):
            cv2.circle(view, (x, y), 6, (0, 0, 255), -1)
            cv2.putText(
                view,
                labels[index],
                (x + 8, y - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
            )

        cv2.putText(
            view,
            f"Clicked {len(self.corners)}/4; R=reset, Q=quit",
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 255, 0),
            2,
        )
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("r"):
            self.corners.clear()
        elif key == ord("q"):
            rclpy.shutdown()

    def mouse_callback(self, event, x, y, _flags, _param):
        if event == cv2.EVENT_LBUTTONDOWN and len(self.corners) < 4:
            self.corners.append((int(x), int(y)))
            if len(self.corners) == 4:
                self.save_corners()

    def save_corners(self):
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "frame_id": self.frame_id,
            "image_width": int(self.image.shape[1]),
            "image_height": int(self.image.shape[0]),
            "corners_px": {
                "top_left": list(self.corners[0]),
                "top_right": list(self.corners[1]),
                "bottom_right": list(self.corners[2]),
                "bottom_left": list(self.corners[3]),
            },
            "stamp": {
                "sec": self.stamp.sec,
                "nanosec": self.stamp.nanosec,
            },
        }
        OUTPUT.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        self.get_logger().info(f"Saved workspace corners to {OUTPUT}")


def main():
    rclpy.init()
    node = WorkspaceCornerRecorder()
    cv2.namedWindow(WINDOW)
    cv2.setMouseCallback(WINDOW, node.mouse_callback)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
