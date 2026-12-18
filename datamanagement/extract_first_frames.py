"""Gem det første kamerabillede fra hver MCAP-fil i en mappe (også i undermapper).

Eksempel (fra repo-roden, i lerobot-miljøet):
    python datamanagement/extract_first_frames.py WRNF/episodes_unfold
    python datamanagement/extract_first_frames.py WRNF/episodes_unfold --output first_frames --depth

Billederne navngives efter MCAP-filen, fx 0_shirt_005_arm_r_..._first.png.
Virker både på rå optagelser og på komprimerede (.small / crop_mcap --compress).
"""

import argparse
from pathlib import Path

from PIL import Image
from rosbags.typesys import Stores, get_typestore

from mcap_to_lerobot import (
    DEPTH_TOPIC,
    IMAGE_TOPIC,
    decode_depth,
    decode_image,
    depth_to_rgb,
    messages,
)


def first_message(path, typestore, topic):
    for _, _, msg in messages(path, typestore, {topic}):
        return msg
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="mappe med .mcap-filer (søges rekursivt)")
    parser.add_argument("--output", type=Path, help="hvor billederne gemmes (standard: <folder>/first_frames)")
    parser.add_argument("--topic", default=IMAGE_TOPIC, help=f"billed-topic (standard: {IMAGE_TOPIC})")
    parser.add_argument("--depth", action="store_true", help="gem også det første depth-billede")
    parser.add_argument("--skip-small", action="store_true",
                        help="spring .small.mcap over når den rå .mcap ligger i samme mappe")
    args = parser.parse_args()

    files = sorted(args.folder.rglob("*.mcap"))
    if args.skip_small:
        files = [f for f in files
                 if not (f.name.endswith(".small.mcap") and f.with_name(f.name[:-len(".small.mcap")] + ".mcap").exists())]
    if not files:
        raise SystemExit(f"Ingen .mcap-filer i {args.folder}")

    output = args.output or args.folder / "first_frames"
    output.mkdir(parents=True, exist_ok=True)
    typestore = get_typestore(Stores.ROS2_LYRICAL)

    saved, failed = 0, []
    for path in files:
        name = path.name[:-len(".mcap")]
        try:
            msg = first_message(path, typestore, args.topic)
            if msg is None:
                raise ValueError(f"ingen beskeder på {args.topic}")
            Image.fromarray(decode_image(msg)).save(output / f"{name}_first.png")

            if args.depth:
                depth = first_message(path, typestore, DEPTH_TOPIC)
                if depth is None:
                    raise ValueError(f"ingen beskeder på {DEPTH_TOPIC}")
                depth_to_rgb(decode_depth(depth)).save(output / f"{name}_first_depth.png")
            saved += 1
            print(f"✓ {path.relative_to(args.folder)}", flush=True)
        except Exception as error:  # én dårlig fil må ikke stoppe resten
            failed.append((path, error))
            print(f"✗ {path.relative_to(args.folder)}: {error}", flush=True)

    print(f"\n{saved}/{len(files)} filer gemt i {output}")
    for path, error in failed:
        print(f"  - {path}: {error}")


if __name__ == "__main__":
    main()
