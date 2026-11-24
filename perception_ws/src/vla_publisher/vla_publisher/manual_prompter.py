import ast
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import rclpy
from std_msgs.msg import String

# Prompterne læses fra TASK_MAP i datamanagement/mcap_to_lerobot.py (træningens prompts),
# så nye tasks dukker op her automatisk. Filen parses i stedet for at importeres,
# så prompteren ikke skal have lerobot/mcap/rosbags installeret.
TASK_FILE = Path('datamanagement') / 'mcap_to_lerobot.py'


def find_task_file(start=Path(__file__).resolve()):
    """Går op fra denne fil (også fra perception_ws/install/...) til repo-roden."""
    for folder in start.parents:
        candidate = folder / TASK_FILE
        if candidate.is_file():
            return candidate
    return None


def load_prompts(task_file):
    """Unikke værdier fra TASK_MAP, i samme rækkefølge som i filen."""
    tree = ast.parse(Path(task_file).read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == 'TASK_MAP' for target in node.targets):
            return list(dict.fromkeys(ast.literal_eval(node.value).values()))
    raise ValueError(f'TASK_MAP ikke fundet i {task_file}')


def main(args=None):
    rclpy.init(args=args)
    node = rclpy.create_node('manual_prompter')
    pub = node.create_publisher(String, '/vla_publisher/vla_string', 10)

    # -p task_file:=/sti/til/mcap_to_lerobot.py hvis repoet ikke kan findes automatisk
    task_file = node.declare_parameter('task_file', '').value or find_task_file()
    PROMPTS = []
    if task_file is None:
        node.get_logger().error(f'Fandt ikke {TASK_FILE}; skriv prompten selv i feltet')
    else:
        PROMPTS = load_prompts(task_file)
        node.get_logger().info(f'{len(PROMPTS)} prompts fra {task_file}')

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
