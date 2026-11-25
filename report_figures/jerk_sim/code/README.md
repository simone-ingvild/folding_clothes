# Jerk analysis code (SmolVLA 5x10 in MuJoCo UR5e sim)

Regenerate the figures in `report_figures/jerk_sim/` from the saved numbers (no sim needed):

    cd report_figures/jerk_sim/code
    ~/.pyenv/versions/3.10.14/bin/python plots.py ..                 # fig1-fig7 from results.json
    ~/.pyenv/versions/3.10.14/bin/python plot_anchor_example.py      # fig8

Needs matplotlib + numpy (the pyenv 3.10.14 env has them).

Full pipeline (recomputes everything; needs the extracted episodes and the sim runs):

| step | script | env |
|---|---|---|
| extract episodes from `dataset (2)` | `extract_lerobot.py 120 150 240 ...` | lerobot conda |
| validate sim vs real robot log | `validate_real.py` | pyenv (mujoco) |
| closed-loop policy rollouts | `rollout.py base noise_rand K50 ckpt1000`, `rollout.py demos` | lerobot conda (starts `sim.py serve` in pyenv) |
| execution what-ifs on recorded chunks | `resim.py base spline5 30 spline5`, `resim.py base linear 30 fix_anchor --pre=anchor`, ... | pyenv |
| metrics -> `results.json` | `analyze.py` | pyenv |
| figures | `plots.py <outdir>`, `plot_anchor_example.py` | pyenv |

`ur5e_2fg7.xml` is the MuJoCo UR5e (menagerie) with a 1.1 kg gripper payload; it expects the
menagerie `assets/` mesh folder next to it.
