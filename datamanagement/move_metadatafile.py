# Copy metadata.yaml from each bag folder into the matching cropped folder.
import argparse
import shutil
from pathlib import Path

parser = argparse.ArgumentParser(description="Copy metadata.yaml files into the cropped folder.")
parser.add_argument("input_folder", help="Folder to search (recursively) for metadata.yaml.")
parser.add_argument("output_folder", nargs="?", help="Default: <input_folder>/cropped.")
args = parser.parse_args()

input_folder = Path(args.input_folder)
output_folder = Path(args.output_folder or input_folder / "cropped")

for metadata in input_folder.rglob("metadata.yaml"):
    if output_folder.resolve() in metadata.resolve().parents:
        continue
    target = output_folder / metadata.relative_to(input_folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(metadata, target)
    print(f"Copied {metadata} -> {target}")
