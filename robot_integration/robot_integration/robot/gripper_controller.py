import rclpy
from onrobot_2fg7_interfaces.srv import Grip


class GripperController:
    """
    ROS 2 controller for the OnRobot 2FG7 gripper.
    """

    MIN_WIDTH_MM = 33.0
    MAX_WIDTH_MM = 71.0

    def __init__(self, node):
        self.node = node

        self.client = node.create_client(
            Grip,
            '/grip'
        )

        self.node.get_logger().info(
            'Waiting for OnRobot 2FG7 grip service...'
        )

        if not self.client.wait_for_service(timeout_sec=5.0):
            raise RuntimeError(
                'OnRobot 2FG7 /grip service is not available.'
            )

        self.node.get_logger().info(
            'OnRobot 2FG7 connected.'
        )

    def open(self):
        """
        Open the gripper fully.
        """
        return self.set_width(self.MAX_WIDTH_MM)

    def close(self):
        """
        Close the gripper fully.
        """
        return self.set_width(self.MIN_WIDTH_MM)

    def set_width(self, width_mm):
        """
        Set the gripper opening width in mm.
        """

        self._validate_width(width_mm)

        request = Grip.Request()
        request.gap = float(width_mm)

        self.node.get_logger().info(
            f'Gripper → {width_mm:.1f} mm'
        )

        future = self.client.call_async(request)

        while not future.done():
            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        if future.exception() is not None:
            raise RuntimeError(
                f'Gripper command failed: {future.exception()}'
            )

        response = future.result()

        self.node.get_logger().info(
            f'Gripper command completed: {response}'
        )

        return response

    def grip(self, width_mm):
        """
        Move the gripper to a specified width.
        """

        return self.set_width(width_mm)

    def _validate_width(self, width_mm):

        if not self.MIN_WIDTH_MM <= width_mm <= self.MAX_WIDTH_MM:
            raise ValueError(
                f'Width must be between '
                f'{self.MIN_WIDTH_MM} and '
                f'{self.MAX_WIDTH_MM} mm. '
                f'Got {width_mm} mm.'
            )