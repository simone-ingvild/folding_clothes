"""Afgør om trøjen er foldet ud fra LPAP-nodens målinger på /folding/garment_measurements.

Publicerer:
  /folding/fold_status        String: INVALID / CONTINUE / STOP_CANDIDATE / STOP
  /folding/fold_rectangle_pct Float32: hvor rektangulær trøjen er i % (til kvalitetskontrol/test)

Foldet = rektangulær (rectangularity) og uden ærmer der stikker ud (solidity) i N billeder i træk.
Indstillingerne er konstanter herunder. Tærsklerne er gæt indtil de er tunet på rigtige billeder.
"""

import csv
import json
import time
from pathlib import Path

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float32, String

MIN_RECTANGLE_PCT = 90.0   # trøjen skal fylde mindst så mange % af sit omsluttende rektangel
MIN_SOLIDITY = 0.95        # ingen ærmer der stikker ud
STABLE_FRAMES = 5          # antal målinger i træk før STOP
LOG_DIR = Path.home() / 'vla_logs'  # CSV med hver måling; None = ingen log


def fold_candidate(measurements, min_rectangle_pct, min_solidity):
    """True/False, eller None hvis målingen ikke kan bruges."""
    rectangularity = measurements.get("rectangularity")
    solidity = measurements.get("solidity")
    if rectangularity is None or solidity is None:
        return None
    return rectangularity * 100 >= min_rectangle_pct and solidity >= min_solidity


class CheckFoldDone(Node):
    def __init__(self):
        super().__init__('check_fold_done')
        self.streak = 0

        self.log = None
        if LOG_DIR:
            path = Path(LOG_DIR) / time.strftime('fold_rectangle_%Y%m%d_%H%M%S.csv')
            path.parent.mkdir(parents=True, exist_ok=True)
            self.log_file = path.open('w', newline='')
            self.log = csv.writer(self.log_file)
            self.log.writerow(['time', 'rectangle_pct', 'solidity', 'status'])
            self.get_logger().info(f'Logger procenter til {path}')

        self.status_pub = self.create_publisher(String, '/folding/fold_status', 10)
        self.rectangle_pub = self.create_publisher(Float32, '/folding/fold_rectangle_pct', 10)
        self.create_subscription(String, '/folding/garment_measurements', self.measurements_callback, 10)

    def measurements_callback(self, msg):
        measurements = json.loads(msg.data)
        candidate = fold_candidate(measurements, MIN_RECTANGLE_PCT, MIN_SOLIDITY)

        if candidate is None:
            self.streak, status = 0, 'INVALID'
        else:
            self.rectangle_pub.publish(Float32(data=float(measurements["rectangularity"] * 100)))
            self.streak = self.streak + 1 if candidate else 0
            status = ('STOP' if self.streak >= STABLE_FRAMES
                      else 'STOP_CANDIDATE' if candidate else 'CONTINUE')
            self.get_logger().info(
                f'{status}: rektangel {measurements["rectangularity"] * 100:.1f} %, '
                f'solidity {measurements["solidity"]:.3f}', throttle_duration_sec=1.0)

        self.status_pub.publish(String(data=status))
        if self.log:
            rectangularity = measurements.get('rectangularity')
            self.log.writerow([f'{time.time():.3f}',
                               '' if rectangularity is None else f'{rectangularity * 100:.1f}',
                               measurements.get('solidity') or '', status])
            self.log_file.flush()


def main(args=None):
    rclpy.init(args=args)
    node = CheckFoldDone()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.try_shutdown()


if __name__ == '__main__':
    main()
