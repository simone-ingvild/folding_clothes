import rclpy
from onrobot_2fg7_interfaces.srv import Grip


class GripperController:
    """
    ROS 2 controller for the OnRobot 2FG7 gripper.

    The gripper is controlled through the /grip ROS 2 service,
    provided by the onrobot_2fg7 driver.
    """

    OPEN_WIDTH_MM = 37.0
    CLOSE_WIDTH_FULL_MM = 6.0
    CLOSE_WIDTH_CUBE_MM = 24.0

    MIN_WIDTH_MM = 5.0
    MAX_WIDTH_MM = 40.0

    MIN_FORCE_N = 20
    MAX_FORCE_N = 100

    MIN_SPEED = 1
    MAX_SPEED = 100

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

    def open(self, speed=50):
        """
        Open the gripper to the configured open width.
        """
        return self.set_width(
            self.OPEN_WIDTH_MM,
            force_n=50,
            speed=speed
        )

    def close(self, width = CLOSE_WIDTH_FULL_MM, force_n=50, speed=50):
        """
        Close the gripper to the configured closed width.
        """
        return self.set_width(
            width,
            force_n=force_n,
            speed=speed
        )

    def grip(self, width_mm, force_n=50, speed=50):
        """
        Move the gripper to a specific width.

        Parameters:
            width_mm: Target gripper width in mm.
            force_n: Gripping force in Newton.
            speed: Gripper speed in percent.
        """
        return self.set_width(
            width_mm,
            force_n=force_n,
            speed=speed
        )

    def set_width(self, width_mm, force_n=50, speed=50):
        """
        Send a width command to the OnRobot 2FG7.
        """

        self._validate_width(width_mm)
        self._validate_force(force_n)
        self._validate_speed(speed)

        request = Grip.Request()

        request.gap = float(width_mm)
        request.force = int(force_n)
        request.speed = int(speed)

        self.node.get_logger().info(
            f'Gripper → '
            f'width={width_mm:.1f} mm, '
            f'force={force_n} N, '
            f'speed={speed}%'
        )

        future = self.client.call_async(request)

        while not future.done():
            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        if future.exception() is not None:
            raise RuntimeError(
                f'Gripper command failed: '
                f'{future.exception()}'
            )

        response = future.result()

        self.node.get_logger().info(
            f'Gripper command completed: {response}'
        )

        return response

    @classmethod
    def _validate_width(cls, width_mm):
        if not cls.MIN_WIDTH_MM <= width_mm <= cls.MAX_WIDTH_MM:
            raise ValueError(
                f'Width must be between '
                f'{cls.MIN_WIDTH_MM} and '
                f'{cls.MAX_WIDTH_MM} mm. '
                f'Got {width_mm} mm.'
            )

    @classmethod
    def _validate_force(cls, force_n):
        if not cls.MIN_FORCE_N <= force_n <= cls.MAX_FORCE_N:
            raise ValueError(
                f'Force must be between '
                f'{cls.MIN_FORCE_N} and '
                f'{cls.MAX_FORCE_N} N. '
                f'Got {force_n} N.'
            )

    @classmethod
    def _validate_speed(cls, speed):
        if not cls.MIN_SPEED <= speed <= cls.MAX_SPEED:
            raise ValueError(
                f'Speed must be between '
                f'{cls.MIN_SPEED} and '
                f'{cls.MAX_SPEED}%. '
                f'Got {speed}%.'
            )