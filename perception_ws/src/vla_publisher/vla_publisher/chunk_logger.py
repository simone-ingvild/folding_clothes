"""Gemmer hvad vla_wrapper ser og sender, så kørsler kan analyseres bagefter.

Hver prompt giver én mappe under log_dir, fx ~/vla_logs/20261112_141503_fold_the_right_sleeve/:

    run.json           model, task, versioner, konstanter, normaliserings-stats, slutårsag
    events.jsonl       én linje pr. chunk, griber-skift, robot_ready osv. (tid = time.monotonic())
    joint_states.csv   alle /joint_states under kørslen (t_mono, t_stamp, 6 led, kommanderet griber)
    camera1_rgb.png    det første RGB-billede modellen fik
    camera2_depth.png  det første depth-billede modellen fik

Logningen må aldrig stoppe robotten: alle fejl her fanges og skrives kun som advarsler.
"""

from datetime import datetime
from enum import Enum
import json
import math
from pathlib import Path
import re
import time


JOINT_CSV_HEADER = (
    't_mono,t_stamp,shoulder_pan,shoulder_lift,elbow,'
    'wrist_1,wrist_2,wrist_3,gripper_cmd_mm\n'
)
JOINT_CSV_COLUMNS = JOINT_CSV_HEADER.count(',') + 1

# Skriv joint states til disk hver gang så mange er samlet (ca. 10 s ved 500 Hz),
# så hukommelsen ikke vokser hvis der går lang tid mellem to chunks.
FLUSH_EVERY_ROWS = 5000


def to_plain(value):
    """Lav værdien om til noget json kan skrive (numpy, torch, enums, tuples, ikke-str nøgler)."""
    if isinstance(value, Enum):
        return to_plain(value.value)
    if isinstance(value, dict):
        return {str(to_plain(k)): to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_plain(v) for v in value]
    if hasattr(value, 'tolist'):  # numpy-arrays, numpy-tal og torch-tensors
        return to_plain(value.tolist())
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _format_number(value):
    value = float(value)
    return f'{value:.6f}' if math.isfinite(value) else str(value)


class ChunkLogger:

    def __init__(self, root, info=print, warn=print):
        self.root = Path(root).expanduser() if root else None
        self.info = info
        self.warn = warn
        self.run_dir = None
        self.meta = None
        self._joint_rows = []

    @property
    def active(self):
        return self.run_dir is not None

    def start(self, task, meta=None):
        """Starter en ny kørsel. meta må være en dict eller en funktion der returnerer en.

        En funktion kaldes kun når logningen er slået til, så det koster intet når den er slået fra.
        """
        if self.root is None:
            return
        self.end('new task started')
        try:
            meta = meta() if callable(meta) else (meta or {})
        except Exception as error:
            meta = {'metadata_error': repr(error)}
        slug = re.sub(r'[^a-z0-9]+', '_', str(task).lower()).strip('_')[:40] or 'task'
        base = self.root / f'{datetime.now():%Y%m%d_%H%M%S}_{slug}'
        run_dir, number = base, 2
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            while True:  # to prompts i samme sekund må ikke dele mappe
                try:
                    run_dir.mkdir()
                    break
                except FileExistsError:
                    run_dir = base.with_name(f'{base.name}_{number}')
                    number += 1
            (run_dir / 'joint_states.csv').write_text(JOINT_CSV_HEADER)
        except Exception as error:
            self.warn(f'VLA-log slået fra for denne task, kan ikke oprette {run_dir}: {error}')
            return
        self.run_dir = run_dir
        self.meta = {
            'task': task,
            'started': datetime.now().isoformat(),
            't_mono_start': time.monotonic(),
            **meta,
        }
        self._joint_rows = []
        self._write_meta()

    def joint_state(self, t_mono, t_stamp, positions, gripper_cmd):
        if not self.active:
            return
        self._joint_rows.append((t_mono, t_stamp, *positions, gripper_cmd))
        if len(self._joint_rows) >= FLUSH_EVERY_ROWS:
            self.flush()

    def event(self, kind, **fields):
        if not self.active:
            return
        try:
            record = to_plain({'type': kind, 't': time.monotonic(), **fields})
            self._append('events.jsonl', json.dumps(record) + '\n')
        except Exception as error:
            self.warn(f'VLA-log: kunne ikke skrive {kind}-event: {error!r}')

    def save_image(self, name, pil_image):
        if not self.active:
            return
        try:
            pil_image.save(self.run_dir / name)
        except Exception as error:
            self.warn(f'VLA-log: kunne ikke gemme {name}: {error!r}')

    def flush(self):
        """Skriver de opsamlede joint states til CSV, så et Ctrl+C højst mister lidt."""
        if not self.active or not self._joint_rows:
            return
        rows, self._joint_rows = self._joint_rows, []
        try:
            text = ''.join(
                ','.join(_format_number(v) for v in row) + '\n'
                for row in rows if len(row) == JOINT_CSV_COLUMNS
            )
            self._append('joint_states.csv', text)
        except Exception as error:
            self.warn(f'VLA-log: kunne ikke skrive joint states: {error!r}')

    def end(self, reason, **fields):
        if not self.active:
            return
        self.flush()
        self.meta.update(ended=datetime.now().isoformat(), t_mono_end=time.monotonic(),
                         end_reason=reason, **fields)
        self._write_meta()
        try:
            self.info(f'VLA-log gemt i {self.run_dir}')
        except Exception:
            pass  # fx hvis ROS-loggeren allerede er lukket ned efter Ctrl+C
        self.run_dir = None
        self.meta = None
        self._joint_rows = []

    def _write_meta(self):
        try:
            text = json.dumps(to_plain(self.meta), indent=2) + '\n'
            (self.run_dir / 'run.json').write_text(text)
        except Exception as error:
            self.warn(f'VLA-log: kunne ikke skrive run.json: {error!r}')

    def _append(self, name, text):
        try:
            with (self.run_dir / name).open('a') as stream:
                stream.write(text)
        except Exception as error:
            self.warn(f'VLA-log: kunne ikke skrive {name}: {error!r}')
