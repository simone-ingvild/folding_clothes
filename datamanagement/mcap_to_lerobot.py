
"""Konvertér MCAP ROS 2-episoder til ét LeRobot v2 dataset.

Forbedret version af dataset_from_mcap_faster.py med:
  - Automatisk task-label mapping baseret på episode-mappenavne
  - Action = state[t+1] (shifted-by-one) for imitation learning
  - Validering efter konvertering
"""

### example of running this script:
# python3 WRNF/mcap_to_lerobot.py \
#     --input WRNF/episodes_cropped \
#     --output WRNF/lerobot_dataset_foam \
#     --repo-id favn/folding_shirts \
#     --fps 12 \
#     --robot-type ur5 \
#     --confirm-clean-output

import argparse
import io
import json
import sys
from bisect import bisect_left
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from mcap.reader import make_reader
from rosbags.typesys import Stores, get_typestore
from lerobot.datasets.lerobot_dataset import LeRobotDataset

# ── ROS 2 topics ────────────────────────────────────────────────
IMAGE_TOPIC = "/camera/camera/color/image_raw"
DEPTH_TOPIC = "/camera/camera/depth/image_rect_raw"
JOINT_TOPIC = "/joint_states"
GRIPPER_TOPIC = "/gripper_state"

JOINT_NAMES = [
    "shoulder_pan_joint",
    "shoulder_lift_joint",
    "elbow_joint",
    "wrist_1_joint",
    "wrist_2_joint",
    "wrist_3_joint",
]

# Kameranøgler som lerobot/smolvla_base forventer (camera1..camera3).
RGB_KEY = "observation.images.camera1"
DEPTH_KEY = "observation.images.camera2"

DEPTH_MIN_MM = 400  # alt tættere end 0,4 m bliver sort; 
DEPTH_MAX_MM = 1400  # alt længere væk end 1.4 m bliver hvidt; 

# ── Task-label mapping ──────────────────────────────────────────
# Suffix fra episode-mappenavnet → naturlig sprogbeskrivelse.
# Suffixerne matches i rækkefølge, så den første der passer vinder.
TASK_MAP = {
    "dup": "pad the shirt flat",
    "dup_r": "pad the shirt flat",
    "dup_l": "pad the shirt flat",
    "arm_r": "fold the right sleeve of the shirt",
    "bot_r": "fold the right bottom corner of the shirt",
    "fin_r": "perform the right final fold of the shirt",
    "arm_l": "fold the left sleeve of the shirt",
    "bot_l": "fold the left bottom corner of the shirt",
    "fin_l": "perform the left final fold of the shirt",
    "tur": "turn the shirt over",
    "tur_r": "turn the shirt over",
    "tur_l": "turn the shirt over",
    "fold_r": "fold the shirt right",
    "fold_l": "fold the shirt left",
    "ufold_r": "straighten",
    "ufold_l": "unfold the shirt left",
    "fold": "fold",
}

def infer_task(episode_name: str) -> str:
    """
    Udleder en task‑label ud fra mappenavnet.
    - Fjerner evt. side‑suffixer som _r, _l, -r, -l.
    - Matcher derefter på de tilbageværende grund‑suffixer.
    """
    base_name = episode_name

    # Gå gennem kortet i længde‑nedadgående rækkefølge (mest specifik først)
    for suffix in sorted(TASK_MAP, key=len, reverse=True):
        if base_name.__contains__(suffix):
            return TASK_MAP[suffix]
# ── MCAP-hjælpefunktioner ───────────────────────────────────────

def messages(path, typestore, topics):
    """Læs beskeder fra en MCAP-fil uden at beholde hele filen i RAM."""
    with path.open("rb") as stream:
        reader = make_reader(stream)
        for schema, channel, msg in reader.iter_messages(topics=topics):
            if schema is None:
                continue
            decoded = typestore.deserialize_cdr(msg.data, schema.name)
            if schema.name == "sensor_msgs/msg/CompressedImage":  # fra shrink_mcap.py
                decoded = uncompress(decoded)
            yield channel.topic, int(msg.log_time), decoded


def uncompress(msg):
    """CompressedImage (JPEG/PNG) -> objekt med samme felter som et rå sensor_msgs/Image."""
    a = np.asarray(Image.open(io.BytesIO(msg.data.tobytes())))
    h, w = a.shape[:2]
    enc = "16UC1" if a.dtype == np.uint16 else "rgb8"
    return SimpleNamespace(height=h, width=w, step=a.strides[0], encoding=enc,
                           data=a.astype(a.dtype.newbyteorder("<")).tobytes())


def decode_image(msg):
    """Konvertér ROS-billedet til RGB og håndtér evt. padding pr. række."""
    h, w, step = int(msg.height), int(msg.width), int(msg.step)
    enc = str(msg.encoding).lower()

    if enc in ("rgb8", "bgr8"):
        channels = 3
    elif enc in ("rgba8", "bgra8"):
        channels = 4
    elif enc == "mono8":
        channels = 1
    else:
        raise ValueError(f"Ikke understøttet billedformat: {msg.encoding}")

    raw = np.frombuffer(msg.data, dtype=np.uint8)
    row_bytes = w * channels
    if step < row_bytes or raw.size < h * step:
        raise ValueError("Billeddata har en uventet størrelse.")

    # Fjern evt. padding efter hver række.
    arr = raw[:h * step].reshape(h, step)[:, :row_bytes]
    arr = arr.reshape(h, w, channels)

    if enc == "bgr8":
        arr = arr[:, :, ::-1]
    elif enc == "rgba8":
        arr = arr[:, :, :3]
    elif enc == "bgra8":
        arr = arr[:, :, [2, 1, 0]]
    elif enc == "mono8":
        arr = np.repeat(arr, 3, axis=2)

    return np.ascontiguousarray(arr)

def decode_depth(msg):
    """
    Decodér en ROS2 depth‑image (uint16) til en 2‑D numpy‑array.
    Depth‑billeder kommer typisk som millimeter‑værdier.
    """
    h, w = int(msg.height), int(msg.width)
    # Depth‑billedet er ofte uint16‑encoded.
    raw = np.frombuffer(msg.data, dtype=np.uint16)
    # Nogle ROS‑bag‑optagelser bruger en “step” (linjelængde) større end w.
    step = int(msg.step) if hasattr(msg, "step") else w * 2
    row_bytes = w * 2  # 2 bytes per pixel for uint16
    if step < row_bytes or raw.size < h * step // 2:
        raise ValueError("Uventet størrelse på depth‑data.")
    arr = raw[:h * step // 2].reshape(h, step // 2)[:, :w]
    return np.ascontiguousarray(arr)



def depth_to_rgb(depth_arr):
    """uint16 mm -> 3-kanals uint8 billede med fast skala (ingen flimren)."""
    d = np.clip(depth_arr.astype(np.float32), DEPTH_MIN_MM, DEPTH_MAX_MM)
    d8 = ((d - DEPTH_MIN_MM) / (DEPTH_MAX_MM - DEPTH_MIN_MM) * 255).astype(np.uint8)
    return Image.fromarray(np.repeat(d8[:, :, None], 3, axis=2))

def first_depth_shape(path, typestore):
    for _, _, msg in messages(path, typestore, {DEPTH_TOPIC}):
        return (int(msg.height), int(msg.width), 3)
    raise ValueError(f"{path.name}: ingen depth-billeder fundet.")

def wrap_wrist_3(wrist_3):
    """Flytter wrist_3 ind inden for ±360° (værdierne er i radianer)."""
    while wrist_3 > 2 * np.pi:
        wrist_3 -= 2 * np.pi
    while wrist_3 < -2 * np.pi:
        wrist_3 += 2 * np.pi
    return wrist_3

def nearest(times, target):
    """Indeks for den tidsværdi, der ligger nærmest target."""
    i = bisect_left(times, target)
    if i == 0:
        return 0
    if i == len(times):
        return len(times) - 1
    return i - 1 if target - times[i - 1] <= times[i] - target else i


# ── Scanning og frame-udskrivning ───────────────────────────────

def scan_file(path, typestore, fps, offset = 0):
    """Første gennemløb: tidsstempler og robottilstande, ingen billedpixels."""
    image_times = []
    joints = []
    grippers = []
    image_shape = None

    print(f"  Scanner: {path.name}", flush=True)
    for topic, t, msg in messages(
        path, typestore, {IMAGE_TOPIC, DEPTH_TOPIC, JOINT_TOPIC, GRIPPER_TOPIC}
    ):
        if topic == IMAGE_TOPIC:
            image_times.append(t)
            shape = (int(msg.height), int(msg.width), 3)
            if image_shape is None:
                image_shape = shape
            elif image_shape != shape:
                raise ValueError(f"Skiftende billedstørrelse i {path.name}")
        elif topic == JOINT_TOPIC:
            names = list(msg.name)
            positions = list(msg.position)
            try:
                q = np.array(
                    [positions[names.index(n)] for n in JOINT_NAMES],
                    dtype=np.float32,
                )
            except (ValueError, IndexError):
                continue
            if np.isfinite(q).all():
                joints.append((t, q))
        elif topic == GRIPPER_TOPIC:
            value = float(msg.data)
            if np.isfinite(value):
                grippers.append((t, value))

    if not image_times or not joints or not grippers:
        raise ValueError(
            f"{path.name}: mangler billeder, ledpositioner eller gribertilstand."
        )

    image_times.sort()

    joints.sort(key=lambda x: x[0])
    grippers.sort(key=lambda x: x[0])

    # Kun startposen wrappes. Resten af episoden får samme offset,
    # så bevægelsen er uændret og wrist_3 ikke hopper midt i episoden.
    wrist_3_start = joints[0][1][5]
    wrist_3_offset = wrap_wrist_3(wrist_3_start) - wrist_3_start
    for _, q in joints:
        q[5] += wrist_3_offset
    joint_times = [x[0] for x in joints]
    gripper_times = [x[0] for x in grippers]

    # Fast samplingfrekvens. Vælg nærmeste billede for hvert tidspunkt.
    period = int(1_000_000_000 / fps)
    sample_times = list(range(image_times[0] + offset*1_000_000, image_times[-1] + 1 + offset*1_000_000, period))

    states = []
    wanted = {}
    for t in sample_times:
        image_t = image_times[nearest(image_times, t)]
        q = joints[nearest(joint_times, t)][1]
        grip = grippers[nearest(gripper_times, t)][1]
        state = np.concatenate((q, np.array([grip], dtype=np.float32)))
        wanted.setdefault(image_t, []).append(len(states))
        states.append((state, int(t), image_t))

    return states, wanted, image_shape, len(image_times)


def build_actions(states):
    """Byg action-array med shifted-by-one: action[t] = state[t+1].

    For den sidste frame bruges state[t] som action (ingen fremtidig tilstand).
    """
    actions = []
    for i in range(len(states)):
        if i < len(states) - 1:
            actions.append(states[i + 1][0].copy())
        else:
            actions.append(states[i][0].copy())
    return actions


def append_episode_frames(path, typestore, states, actions, wanted, dataset, task):
    remaining = set(wanted)
    written = 0

    # Indeksér depth-tidsstempler (kun tider + rå bytes, ikke decodet).
    depth_times, depth_msgs = [], []
    for _, t, msg in messages(path, typestore, {DEPTH_TOPIC}):
        depth_times.append(t)
        depth_msgs.append(msg)
    if not depth_times:
        raise RuntimeError(f"{path.name}: ingen depth-billeder.")
    order = sorted(range(len(depth_times)), key=depth_times.__getitem__)
    depth_times = [depth_times[i] for i in order]
    depth_msgs = [depth_msgs[i] for i in order]

    for topic, t, msg in messages(path, typestore, {IMAGE_TOPIC}):
        if t not in remaining:
            continue

        image = Image.fromarray(decode_image(msg))
        depth_img = depth_to_rgb(decode_depth(depth_msgs[nearest(depth_times, t)]))

        for row_index in wanted[t]:
            dataset.add_frame({
                RGB_KEY: image,
                DEPTH_KEY: depth_img,
                "observation.state": states[row_index][0],
                "action": actions[row_index],
                "task": task,
            })
            written += 1

        remaining.remove(t)
        if written % 50 == 0:
            print(f"    Tilføjet {written} frames", flush=True)
        if not remaining:
            break

    if remaining:
        raise RuntimeError(f"Kunne ikke genfinde {len(remaining)} billedtidsstempler.")
    return written
# ── Validering ──────────────────────────────────────────────────

def validate_dataset(output_path, repo_id, expected_episodes):
    """Indlæs datasættet og udfør basale tjek."""
    print("\n── Validering ──", flush=True)
    try:
        ds = LeRobotDataset(repo_id=repo_id, root=output_path)
        n_episodes = ds.meta.total_episodes
        n_frames = ds.meta.total_frames
        print(f"  Episoder: {n_episodes} (forventet: {expected_episodes})")
        print(f"  Frames:   {n_frames}")

        if n_episodes != expected_episodes:
            print(f"  ⚠ Antal episoder matcher ikke!")
        else:
            print(f"  ✓ Antal episoder matcher.")

        # Tjek at vi kan læse den første frame.
        sample = ds[0]
        obs_shape = sample[RGB_KEY].shape
        state_shape = sample["observation.state"].shape
        action_shape = sample["action"].shape
        print(f"  Billede shape:  {obs_shape}")
        print(f"  State shape:    {state_shape}")
        print(f"  Action shape:   {action_shape}")
        print(f"  Task (frame 0): {sample.get('task', 'N/A')}")
        print("  ✓ Dataset validering OK.")

    except Exception as e:
        print(f"  ✗ Validering fejlede: {e}", file=sys.stderr)


# ── Hovedprogram ────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Konvertér MCAP-episoder til ét LeRobot v2 dataset."
    )
    parser.add_argument(
        "--input", required=True,
        help="Mappe med episode-undermapper (hver med én MCAP + metadata.yaml)."
    )
    parser.add_argument(
        "--output", required=True,
        help="Lokal mappe til det nye dataset, fx ~/folding_clothes/lerobot_dataset."
    )
    parser.add_argument(
        "--repo-id", required=True,
        help="LeRobot-dataset-id, fx charlotte/folding_shirts."
    )
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--robot-type", default="ur5")
    parser.add_argument(
        "--confirm-clean-output", action="store_true",
        help="Bekræft at output er nyt og ikke indeholder data, der skal bevares."
    )
    parser.add_argument(
        "--skip-validation", action="store_true",
        help="Spring validering over efter konvertering."
    )
    args = parser.parse_args()

    source = Path(args.input).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()

    if not source.is_dir():
        parser.error(f"Input-mappen findes ikke: {source}")
    if not 1 <= args.fps <= 60:
        parser.error("--fps skal være mellem 1 og 60.")
    if not args.confirm_clean_output:
        parser.error(
            "Kontrollér outputmappen og tilføj --confirm-clean-output, "
            "når du er sikker på, at output er nyt."
        )
    if output.exists() and any(output.iterdir()):
        parser.error(
            f"Outputmappen er ikke tom: {output}. Vælg en ny mappe; "
            "scriptet overskriver ikke eksisterende data."
        )

    # Find alle episode-mapper (de der indeholder en .mcap-fil).
    episode_dirs = sorted(
        d for d in source.iterdir()
        if d.is_dir() and any(d.glob("*.mcap"))
    )
    if not episode_dirs:
        parser.error(f"Fandt ingen episode-mapper med MCAP-filer under {source}")

    print(f"Fandt {len(episode_dirs)} episoder.", flush=True)
    print(flush=True)

    # Vis task-mapping oversigt.
    print("Task-label mapping:")
    for d in episode_dirs:
        task = infer_task(d.name)
        print(f"  {d.name:30s} → {task}")
    print(flush=True)

    typestore = get_typestore(Stores.ROS2_LYRICAL)

    # Scan første episode for at finde billeddimensioner.
    first_mcap = next(episode_dirs[0].glob("*.mcap"))
    first_states, first_wanted, shape, first_image_count = scan_file(
        first_mcap, typestore, args.fps
    )
    depth_shape = first_depth_shape(first_mcap, typestore)
    features = {
        RGB_KEY: {
            "dtype": "video",
            "shape": shape,
            "names": ["height", "width", "channels"],
        },
        DEPTH_KEY: {
            "dtype": "video",
            "shape": depth_shape,
            "names": ["height", "width", "channels"],
            },
        "observation.state": {
            "dtype": "float32",
            "shape": (7,),
            "names": [
                "shoulder_pan", "shoulder_lift", "elbow",
                "wrist_1", "wrist_2", "wrist_3", "gripper_opening_mm",
            ],
        },
        "action": {
            "dtype": "float32",
            "shape": (7,),
            "names": [
                "shoulder_pan", "shoulder_lift", "elbow",
                "wrist_1", "wrist_2", "wrist_3", "gripper_opening_mm",
            ],
        },
    }

    dataset = LeRobotDataset.create(
        repo_id=args.repo_id,
        root=output,
        fps=args.fps,
        robot_type=args.robot_type,
        features=features,
        use_videos=True,
    )

    log = []
    total_frames = 0
    failed = []

    for ep_num, ep_dir in enumerate(episode_dirs, start=1):
        mcap_file = next(ep_dir.glob("*.mcap"))
        task = infer_task(ep_dir.name)

        print(f"\n{'='*60}", flush=True)
        print(
            f"Episode {ep_num}/{len(episode_dirs)}: {ep_dir.name}",
            flush=True,
        )
        print(f"  Task: {task}", flush=True)
        print(f"  Fil:  {mcap_file.name}", flush=True)

        try:
            if ep_num == 1:
                states, wanted = first_states, first_wanted
                image_count = first_image_count
            else:
                states, wanted, this_shape, image_count = scan_file(
                    mcap_file, typestore, args.fps, offset = 0
                )
                if this_shape != shape:
                    raise ValueError(
                        f"{mcap_file.name} har billedstørrelse {this_shape}, "
                        f"men første fil havde {shape}."
                    )

            actions = build_actions(states)

            count = append_episode_frames(
                mcap_file, typestore, states, actions, wanted, dataset, task
            )
            dataset.save_episode()
            total_frames += count
            log.append({
                "episode_dir": ep_dir.name,
                "file": str(mcap_file),
                "task": task,
                "camera_messages": image_count,
                "frames": count,
            })
            print(
                f"  ✓ Gemt episode med {count} frames. Total: {total_frames}",
                flush=True,
            )

            # Same episode again with 41 offset to get more episodes
            states, wanted, this_shape, image_count = scan_file(
                mcap_file, typestore, args.fps, offset = 41 
            )
            if this_shape != shape:
                raise ValueError(
                    f"{mcap_file.name} har billedstørrelse {this_shape}, "
                    f"men første fil havde {shape}."
                )

            actions = build_actions(states)

            count = append_episode_frames(
                mcap_file, typestore, states, actions, wanted, dataset, task
            )
            dataset.save_episode()
            total_frames += count
            log.append({
                "episode_dir": ep_dir.name,
                "file": str(mcap_file),
                "task": task,
                "camera_messages": image_count,
                "frames": count,
            })
            print(
                f"  ✓ Gemt episode med {count} frames. Total: {total_frames}",
                flush=True,
            )

        except Exception as e:
            print(f"  ✗ FEJL: {e}", file=sys.stderr, flush=True)
            failed.append({"episode_dir": ep_dir.name, "error": str(e)})
            dataset.clear_episode_buffer()  # smid halvfærdig episode væk

    dataset.finalize()  # ÉN gang, efter alle episoder – skriver parquet-footers

    # Gem konverteringslog.
    log_path = output / "conversion_info.json"
    log_path.write_text(json.dumps({
        "input": str(source),
        "repo_id": args.repo_id,
        "fps": args.fps,
        "robot_type": args.robot_type,
        "total_episodes": len(log),
        "total_frames": total_frames,
        "failed_episodes": failed,
        "episodes": log,
        "notes": {
            "action_strategy": (
                "action[t] = observation.state[t+1] (shifted-by-one). "
                "For den sidste frame i hver episode: action[t] = state[t]."
            ),
            "task_labels": (
                "Automatisk udledt fra episode-mappenavn via suffix-mapping."
            ),
        },
    }, indent=2, ensure_ascii=False))

    print(f"\n{'='*60}", flush=True)
    print(f"FÆRDIG: {len(log)} episoder, {total_frames} frames.", flush=True)
    if failed:
        print(f"FEJLEDE: {len(failed)} episoder:", flush=True)
        for f in failed:
            print(f"  - {f['episode_dir']}: {f['error']}", flush=True)
    print(f"Dataset: {output}", flush=True)
    print(f"Log:     {log_path}", flush=True)

    # Validering.
    if not args.skip_validation and not failed:
        validate_dataset(output, args.repo_id, len(log))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAfbrudt.", file=sys.stderr)
        sys.exit(130)