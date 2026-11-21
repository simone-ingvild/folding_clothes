
import math
import time

import rclpy
from onrobot_2fg7_interfaces.srv import Grip
from onrobot_2fg7_interfaces.msg import Status


class GripperController:

    OPEN_WIDTH_MM = 71.0
    CLOSE_WIDTH_MM = 34.0

    MIN_WIDTH_MM = 33.0
    MAX_WIDTH_MM = 71.0

    MIN_FORCE_N = 20
    MAX_FORCE_N = 100

    MIN_SPEED = 1
    MAX_SPEED = 100

    SERVICE_TIMEOUT = 5.0
    STATUS_TIMEOUT = 5.0

    def __init__(self, node):
        self.node = node

        self.client = node.create_client(
            Grip,
            '/grip'
        )

        self.status = None
        self.status_timestamp = None
        self.status_count = 0

        self.status_subscription = node.create_subscription(
            Status,
            '/onrobot_2fg7_status',
            self.status_callback,
            10
        )

        self.node.get_logger().info(
            'Waiting for OnRobot 2FG7 grip service...'
        )

        if not self.client.wait_for_service(
            timeout_sec=self.SERVICE_TIMEOUT
        ):
            raise RuntimeError(
                'OnRobot 2FG7 /grip service is unavailable.'
            )

        self.node.get_logger().info(
            'OnRobot 2FG7 grip service connected.'
        )

    def status_callback(self, message):
        self.status = message
        self.status_timestamp = time.monotonic()
        self.status_count += 1

    def get_status(self):
        if self.status is None:
            return None

        if (
            time.monotonic() - self.status_timestamp
            > self.STATUS_TIMEOUT
        ):
            return None

        return self.status

    def wait_for_status(self, timeout=STATUS_TIMEOUT):
        start = time.monotonic()

        while rclpy.ok():
            if self.get_status() is not None:
                return True

            if time.monotonic() - start >= timeout:
                raise TimeoutError(
                    'No fresh OnRobot status message received.'
                )

            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        return False

    def wait_until_idle(self, timeout=15.0):
        start = time.monotonic()

        while rclpy.ok():
            status = self.get_status()

            if status is not None:
                if status.error_linear_sensor:
                    raise RuntimeError(
                        'OnRobot linear sensor error.'
                    )

                if status.error_not_calibrated:
                    raise RuntimeError(
                        'OnRobot gripper is not calibrated.'
                    )

                if not status.busy:
                    return True

            if time.monotonic() - start >= timeout:
                raise TimeoutError(
                    'Gripper did not reach idle state.'
                )

            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        return False

    def wait_for_grip(self, timeout=5.0):
        start = time.monotonic()

        while rclpy.ok():
            status = self.get_status()

            if status is not None:
                if status.error_linear_sensor:
                    raise RuntimeError(
                        'OnRobot linear sensor error.'
                    )

                if status.error_not_calibrated:
                    raise RuntimeError(
                        'OnRobot gripper is not calibrated.'
                    )

                if status.grip_detected and not status.busy:
                    return True

            if time.monotonic() - start >= timeout:
                return False

            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        return False

    def open(self, speed=50):
        return self.set_width(
            self.OPEN_WIDTH_MM,
            force_n=50,
            speed=speed
        )

    def close(self, force_n=50, speed=50):
        return self.set_width(
            self.CLOSE_WIDTH_MM,
            force_n=force_n,
            speed=speed
        )

    def grip(self, width_mm, force_n=50, speed=50):
        return self.set_width(
            width_mm,
            force_n=force_n,
            speed=speed
        )

    def set_width(self, width_mm, force_n=50, speed=50):

        self._validate_width(width_mm)
        self._validate_force(force_n)
        self._validate_speed(speed)

        request = Grip.Request()

        request.gap = float(width_mm)
        request.force = int(force_n)
        request.speed = int(speed)

        self.node.get_logger().info(
            f'Gripper command: '
            f'width={width_mm:.1f} mm, '
            f'force={force_n} N, '
            f'speed={speed}%'
        )

        future = self.client.call_async(request)

        start = time.monotonic()

        while not future.done():
            if time.monotonic() - start >= self.SERVICE_TIMEOUT:
                raise TimeoutError(
                    'OnRobot grip service timed out.'
                )

            rclpy.spin_once(
                self.node,
                timeout_sec=0.1
            )

        if future.exception() is not None:
            raise RuntimeError(
                f'Gripper service failed: {future.exception()}'
            )

        response = future.result()

        self.node.get_logger().info(
            f'Gripper service returned status={response.status}. '
            'This field is not interpreted as a success code.'
        )

        return response

    @classmethod
    def _validate_width(cls, width_mm):
        if (
            not math.isfinite(width_mm)
            or not cls.MIN_WIDTH_MM <= width_mm <= cls.MAX_WIDTH_MM
        ):
            raise ValueError(
                f'Width must be between '
                f'{cls.MIN_WIDTH_MM} and {cls.MAX_WIDTH_MM} mm.'
            )

    @classmethod
    def _validate_force(cls, force_n):
        if (
            not isinstance(force_n, int)
            or not cls.MIN_FORCE_N <= force_n <= cls.MAX_FORCE_N
        ):
            raise ValueError(
                f'Force must be between '
                f'{cls.MIN_FORCE_N} and {cls.MAX_FORCE_N} N.'
            )

    @classmethod
    def _validate_speed(cls, speed):
        if (
            not isinstance(speed, int)
            or not cls.MIN_SPEED <= speed <= cls.MAX_SPEED
        ):
            raise ValueError(
                f'Speed must be between '
                f'{cls.MIN_SPEED} and {cls.MAX_SPEED}%.'
            )
