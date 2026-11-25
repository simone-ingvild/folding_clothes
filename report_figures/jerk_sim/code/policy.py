"""Load the SmolVLA checkpoint exactly as perception_ws/.../vla_wrapper.py does (CPU)."""
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import torch
from lerobot.configs.policies import PreTrainedConfig
from lerobot.policies.factory import make_pre_post_processors
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

MODEL = "/home/andreas/folding_clothes/lerobot_dataset_5x10_model/checkpoints/last/pretrained_model"


class Policy:
    def __init__(self, model_id=MODEL, device="cpu"):
        torch.set_num_threads(8)
        self.device = torch.device(device)
        cfg = json.loads((Path(model_id) / "config.json").read_text())
        for k in ("pretrained_revision", "dtype", "optimizer_fused"):
            cfg.pop(k, None)
        with tempfile.TemporaryDirectory() as d:
            Path(d, "config.json").write_text(json.dumps(cfg))
            config = PreTrainedConfig.from_pretrained(d, cli_overrides=["--device", device])
        self.policy = SmolVLAPolicy.from_pretrained(model_id, config=config).to(self.device).eval()

        tok = Path(model_id) / "tokenizer"
        tc = json.loads((tok / "tokenizer_config.json").read_text())
        if tc.get("tokenizer_class") == "TokenizersBackend":
            self._tmp = tempfile.TemporaryDirectory()
            out = Path(self._tmp.name)
            shutil.copy2(tok / "tokenizer.json", out)
            if (tok / "chat_template.jinja").is_file():
                shutil.copy2(tok / "chat_template.jinja", out)
            tc["tokenizer_class"] = "PreTrainedTokenizerFast"
            tc["extra_special_tokens"] = tc.pop("model_specific_special_tokens", {})
            (out / "tokenizer_config.json").write_text(json.dumps(tc))
            tok = out
        self.pre, self.post = make_pre_post_processors(
            self.policy.config, model_id,
            preprocessor_overrides={"device_processor": {"device": device},
                                    "tokenizer_processor": {"tokenizer_name": str(tok)}},
        )

    def reset(self):
        self.policy.reset()

    def chunk(self, rgb, depth, state, task, noise=None):
        """rgb/depth: HxWx3 uint8, state: (7,) -> (50, 7) actions in rad / mm.

        noise=None -> zero noise (what vla_wrapper does now); a tensor -> that noise.
        """
        frame = {
            "task": task,
            "observation.images.camera1": torch.from_numpy(rgb).permute(2, 0, 1).float() / 255,
            "observation.images.camera2": torch.from_numpy(depth).permute(2, 0, 1).float() / 255,
            "observation.state": torch.tensor(state, dtype=torch.float32),
        }
        batch = self.pre(frame)
        c = self.policy.config
        if noise is None:
            noise = torch.zeros(1, c.chunk_size, c.max_action_dim)
        with torch.inference_mode():
            out = self.policy.predict_action_chunk(batch, noise=noise)
            out = self.post(out)
        return out.cpu().numpy()[0]


if __name__ == "__main__":
    import time
    d = np.load(Path(__file__).with_name("ep_arm_r.npz"))
    p = Policy()
    s = d["state"][0].copy()
    for i in range(2):
        t = time.time()
        a = p.chunk(d["rgb"][0], d["depth"][0], s, str(d["task"]))
        print(f"inference {time.time()-t:.1f}s", a.shape)
    print(np.round(a[:5], 3))
    print("state0", np.round(s, 3))
