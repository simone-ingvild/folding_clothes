import tkinter as tk
from tkinter import ttk

import rclpy
from std_msgs.msg import String

# Same task strings as datamanagement/mcap_to_lerobot.py TASK_MAP (the training prompts).
PROMPTS = [
    "pad the shirt flat",
    "fold the right sleeve of the shirt",
    "fold the left sleeve of the shirt",
    "fold the right bottom corner of the shirt",
    "fold the left bottom corner of the shirt",
    "perform the right final fold of the shirt",
    "perform the left final fold of the shirt",
    "turn the shirt over",
    "fold the shirt right",
    "fold the shirt left",
    "unfold the shirt right",
    "unfold the shirt left",
]


def main(args=None):
    rclpy.init(args=args)
    node = rclpy.create_node('manual_prompter')
    pub = node.create_publisher(String, '/vla_publisher/vla_string', 10)

    root = tk.Tk()
    root.title('Manual prompter')
    box = ttk.Combobox(root, values=PROMPTS, width=45)  # editable: pick or type
    box.pack(side=tk.LEFT, padx=5, pady=5)

    def send(_=None):
        text = box.get().strip()
        if text:
            pub.publish(String(data=text))
            node.get_logger().info(f'Publishing: "{text}"')

    box.bind('<Return>', send)
    ttk.Button(root, text='Send', command=send).pack(side=tk.LEFT, padx=5, pady=5)

    root.mainloop()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
