import cv2
import rclpy

from rclpy.node import Node
from sensor_msgs.msg import Image
import os


class DummyImageSender(Node):

    def __init__(self):
        super().__init__('dummy_image_sender')

        video_path = os.path.expanduser('~/folding_clothes/perception_ws/src/vla_publisher/vla_publisher/dummy_publishers/video.mp4')

        self.vidcap = cv2.VideoCapture(video_path)

        if not self.vidcap.isOpened():
            self.get_logger().error('Could not open video.mp4')
            return

        timer_period = 0.5 

        self.current_frame = 0

        current_frame_image = None

        self.publisher_ = self.create_publisher(
            Image,
            '/camera/camera/color/image_raw',
            10
        )

        self.publisher_depth_ = self.create_publisher(
            Image,
            '/camera/camera/depth/image_rect_raw',
            10
        )

        self.timer = self.create_timer(
            timer_period,
            self.publish_image_from_video
        )

        self.timer_depth = self.create_timer(
            timer_period,
            self.publish_depth_image
        )

    def publish_image_from_video(self):

        success, image = self.vidcap.read()

        if not success:
            self.get_logger().info('End of video reached. Restarting video...')
            self.vidcap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            return

        msg = Image()

        msg.header.stamp = self.get_clock().now().to_msg()
        msg.height = image.shape[0]
        msg.width = image.shape[1]
        msg.encoding = 'bgr8'
        msg.step = msg.width * 3
        msg.data = image.tobytes()

        self.publisher_.publish(msg)

        self.get_logger().info(
            f'Publishing image frame: {self.current_frame}'
        )
        self.current_frame_image = image
        self.current_frame += 1

    def publish_depth_image(self):
        image = self.current_frame_image
        if image is None:
            self.get_logger().info('No image available to convert to depth.')
            return
        converted_image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        msg = Image()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.height = converted_image.shape[0]
        msg.width = converted_image.shape[1]
        msg.encoding = 'mono8'
        msg.step = msg.width
        msg.data = converted_image.tobytes()

        self.publisher_depth_.publish(msg)

        self.get_logger().info(
            f'Publishing depth image frame: {self.current_frame}'
        )

def main(args=None):
    rclpy.init(args=args)

    node = DummyImageSender()

    rclpy.spin(node)

    node.vidcap.release()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()