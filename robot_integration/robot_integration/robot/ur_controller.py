import math

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectory
from trajectory_msgs.msg import JointTrajectoryPoint


class URController(Node):

    JOINT_NAMES = [
        'shoulder_pan_joint',
        'shoulder_lift_joint',
        'elbow_joint',
        'wrist_1_joint',
        'wrist_2_joint',
        'wrist_3_joint'
    ]

    def __init__(self):
        super().__init__('ur_controller')

        # The UR joint trajectory controller uses BEST_EFFORT QoS.
        qos = QoSProfile(
            depth=10,
            reliability=ReliabilityPolicy.BEST_EFFORT
        )

        # Publisher for robot movement commands.
        self.publisher = self.create_publisher(
            JointTrajectory,
            '/joint_trajectory_controller/joint_trajectory',
            qos
        )

        # Subscriber for the robot's current joint positions.
        self.subscription = self.create_subscription(
            JointState,
            '/joint_states',
            self.joint_state_callback,
            10
        )

        self.current_positions = {}

    def joint_state_callback(self, msg):

        for name, position in zip(msg.name, msg.position):
            self.current_positions[name] = position

    def get_current_positions(self):

        if not all(
            joint in self.current_positions
            for joint in self.JOINT_NAMES
        ):
            return None

        return [
            self.current_positions[joint]
            for joint in self.JOINT_NAMES
        ]

    def move_joint(self, joint_name, degrees, duration=5.0):

        # Check that the requested joint exists.
        if joint_name not in self.JOINT_NAMES:
            raise ValueError(
                f"Unknown joint: {joint_name}\n"
                f"Available joints: {self.JOINT_NAMES}"
            )

        # Get the robot's current position.
        positions = self.get_current_positions()

        if positions is None:
            self.get_logger().error(
                'No complete joint state received.'
            )
            return False

        # Find the requested joint.
        joint_index = self.JOINT_NAMES.index(joint_name)

        current_position = positions[joint_index]

        # Convert degrees to radians.
        movement = math.radians(degrees)

        # Calculate target position.
        target_position = current_position + movement

        # Change only the requested joint.
        positions[joint_index] = target_position

        # Create trajectory message.
        trajectory = JointTrajectory()

        trajectory.joint_names = self.JOINT_NAMES

        point = JointTrajectoryPoint()

        point.positions = positions

        # Movement duration.
        seconds = int(duration)
        nanoseconds = int(
            (duration - seconds) * 1e9
        )

        point.time_from_start.sec = seconds
        point.time_from_start.nanosec = nanoseconds

        trajectory.points.append(point)

        # Wait for the trajectory controller to connect.
        self.get_logger().info(
            'Waiting for trajectory controller...'
        )

        for _ in range(50):

            if self.publisher.get_subscription_count() > 0:
                break

            rclpy.spin_once(
                self,
                timeout_sec=0.1
            )

        # Check connection.
        if self.publisher.get_subscription_count() == 0:

            self.get_logger().error(
                'No trajectory controller connected.'
            )

            return False

        # Send trajectory.
        self.publisher.publish(trajectory)

        self.get_logger().info(
            f'{joint_name}: '
            f'{math.degrees(current_position):.2f}° '
            f'→ '
            f'{math.degrees(target_position):.2f}°'
        )

        return True
