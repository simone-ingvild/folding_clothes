# python datamanagement/crop_mcap.py dataset episodes_cropped --compress
import mcap as mcap

from mcap_ros2.reader import read_ros2_messages

from mcap.reader import make_reader
from mcap.writer import Writer
from mcap_ros2.reader import read_ros2_messages


def find_start_end_times(input_file, threshold=0.01):
    samples = []

    # Only decode joint states; decoding the image topics is slow and unused.
    for msg in read_ros2_messages(
        input_file, topics=["/joint_states", "joint_states"]
    ):
        samples.append((msg.log_time_ns, list(msg.ros_msg.position)))

    if not samples:
        return None, None

    def displacement(positions, reference):
        return max(
            abs(current - ref)
            for current, ref in zip(positions, reference)
        )

    # Joint states are published at ~500 Hz, so per-sample deltas are tiny.
    # Instead measure how far the arm has moved from its resting pose at the
    # start (for the start time) and at the end (for the end time).
    initial_positions = samples[0][1]
    final_positions = samples[-1][1]

    start_time = next(
        (t for t, p in samples if displacement(p, initial_positions) > threshold),
        None,
    )
    end_time = next(
        (t for t, p in reversed(samples) if displacement(p, final_positions) > threshold),
        None,
    )

    if start_time is None or end_time is None:
        return None, None

    # Add 1 second of context before and after movement
    start_time -= 1_000_000_000
    end_time += 1_000_000_000

    return start_time, end_time



def crop_mcap(input_file, output_file, compress=False):
    start_time, end_time = find_start_end_times(input_file)

    if start_time is None:
        print("No movement detected. Output not created.")
        return False

    if compress:  # color -> JPEG q95, depth -> lossless PNG (see shrink_mcap.py)
        from shrink_mcap import CI, CI_DEF, compress as compress_image
    is_image = lambda name: compress and name == "sensor_msgs/msg/Image"

    with open(input_file, "rb") as source, open(output_file, "wb") as target:
        reader = make_reader(source)
        writer = Writer(target)
        writer.start(profile="ros2")

        # Preserve schemas and channels while copying selected messages.
        summary = reader.get_summary()
        if summary is None:
            raise RuntimeError("MCAP file has no summary.")

        schema_map = {}
        channel_map = {}

        for schema in summary.schemas.values():
            schema_map[schema.id] = writer.register_schema(
                name=CI if is_image(schema.name) else schema.name,
                encoding=schema.encoding,
                data=CI_DEF if is_image(schema.name) else schema.data,
            )

        for channel in summary.channels.values():
            channel_map[channel.id] = writer.register_channel(
                topic=channel.topic,
                message_encoding=channel.message_encoding,
                schema_id=(
                    schema_map[channel.schema_id]
                    if channel.schema_id else 0
                ),
                metadata=channel.metadata,
            )

        for schema, channel, message in reader.iter_messages():
            if start_time <= message.log_time <= end_time:
                writer.add_message(
                    channel_id=channel_map[channel.id],
                    log_time=message.log_time,
                    publish_time=message.publish_time,
                    data=compress_image(message.data) if is_image(schema.name) else message.data,
                    sequence=message.sequence,
                )

        writer.finish()

    print(f"Movement window: {start_time} to {end_time}")
    print(f"Cropped MCAP saved to: {output_file}")
    return True


# Main function to execute the cropping
if __name__ == "__main__":
    import argparse

    from pathlib import Path

    parser = argparse.ArgumentParser(
        description="Crop all MCAP files in a folder based on joint movement."
    )
    parser.add_argument("input_folder", help="Folder to search (recursively) for MCAP files.")
    parser.add_argument(
        "output_folder",
        nargs="?",
        help="Where to write cropped files (default: <input_folder>/cropped).",
    )
    parser.add_argument(
        "--compress", action="store_true",
        help="Also store color as JPEG (q95) and depth as lossless PNG (~3x smaller).",
    )
    args = parser.parse_args()

    input_folder = Path(args.input_folder)
    output_folder = (
        Path(args.output_folder) if args.output_folder else input_folder / "cropped"
    )

    # Skip anything already in the output folder so reruns don't re-crop it.
    input_files = sorted(
        path for path in input_folder.rglob("*.mcap")
        if output_folder.resolve() not in path.resolve().parents
    )

    if not input_files:
        print(f"No MCAP files found in {input_folder}")

    # cropped.txt lists every cropped file.
    output_folder.mkdir(parents=True, exist_ok=True)
    cropped_log = output_folder / "cropped.txt"
    cropped = set(cropped_log.read_text().splitlines()) if cropped_log.exists() else set()

    for input_file in input_files:
        # Mirror the input folder structure inside the output folder.
        relative = input_file.relative_to(input_folder)
        output_file = output_folder / relative
        output_file.parent.mkdir(parents=True, exist_ok=True)

        if str(relative) in cropped:
            print(f"Already cropped, skipping {input_file}")
            continue

        print(f"Cropping {input_file}")
        if crop_mcap(str(input_file), str(output_file), compress=args.compress):
            with open(cropped_log, "a") as log:
                log.write(f"{relative}\n")