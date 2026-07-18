# 只评估 pred的原始结果

import os
import subprocess
from pathlib import Path

# ===================== 配置 =====================
TARGET_DIR = "2026-07-07-17-54-42_HC_all_512_data_rotate_flip_original_loss_raster_256_mixture_test"
SIZE = 512

GT_DIR = Path("../data_512/GT")
PRED_ROOT = Path(f"../CAGE_Results/{TARGET_DIR}/cage_pred")
LOG_ROOT = Path(f"../CAGE_Results/{TARGET_DIR}/logs")
MATRIX_DIR = Path("../data_512/R")

THRESHOLDS = [0.02, 0.05, 0.10]

# ===================== 准备目录 =====================
LOG_ROOT.mkdir(parents=True, exist_ok=True)

print("========== EVAL CONFIG ==========")
print(f"TARGET_DIR : {TARGET_DIR}")
print(f"SIZE       : {SIZE}")
print(f"GT_DIR     : {GT_DIR}")
print(f"PRED_ROOT  : {PRED_ROOT}")
print(f"LOG_ROOT   : {LOG_ROOT}")
print(f"MATRIX_DIR : {MATRIX_DIR}")
print(f"THRESHOLDS : {THRESHOLDS}")
print("=================================")

# ===================== 执行评估 =====================
for thr in THRESHOLDS:
    thr_str = f"{thr:.2f}"

    # 按阈值分子目录：logs/0.02/、logs/0.05/、logs/0.10/
    thr_dir = LOG_ROOT / thr_str
    pred_json_dir = thr_dir / "pred"
    thr_dir.mkdir(parents=True, exist_ok=True)
    pred_json_dir.mkdir(parents=True, exist_ok=True)

    out_file = thr_dir / f"eval_{thr_str}_only_pred.txt"
    log_file = thr_dir / f"eval_{thr_str}_only_pred.log"

    cmd = [
        "python", "script_eval.py",
        "--gt_dir", str(GT_DIR),
        "--pred_dir", str(PRED_ROOT),
        "--threshold", thr_str,  
        "--size", str(SIZE),
        "--out_file", str(out_file),
        "--mode", "pred",
        "--matrix_dir", str(MATRIX_DIR),
        "--match_output_dir", str(pred_json_dir),
    ]

    print(f"[RUN] {' '.join(cmd)}")

    with open(log_file, "w", encoding="utf-8") as log_f:
        subprocess.run(
            cmd,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            check=True
        )

print("All evaluations finished.")