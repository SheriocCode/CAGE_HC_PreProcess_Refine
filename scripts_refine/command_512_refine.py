import os
import subprocess
import sys
from pathlib import Path

# ===================== 配置 =====================
TARGET_DIR = "2026-07-07-17-54-42_HC_all_512_data_rotate_flip_original_loss_raster_256_mixture_test"

PRED_ROOT = Path(f"../CAGE_Results/{TARGET_DIR}/cage_pred")
LAS_DIR = Path(f"../CAGE_Results/{TARGET_DIR}/LAS")
MATRIX_DIR = Path(f"../CAGE_Results/{TARGET_DIR}/R")
OUTPUT_DIR = Path(f"../CAGE_Results/{TARGET_DIR}")
REFINE_EXE = Path("../bin/CAGERefine.exe")

MIN_WALL_LEN = 0.2
TWICE_MATCHING = True

# ===================== 准备目录 =====================
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

print("========== REFINE CONFIG ==========")
print(f"TARGET_DIR     : {TARGET_DIR}")
print(f"PRED_ROOT      : {PRED_ROOT}")
print(f"LAS_DIR        : {LAS_DIR}")
print(f"MATRIX_DIR     : {MATRIX_DIR}")
print(f"OUTPUT_DIR     : {OUTPUT_DIR}")
print(f"REFINE_EXE     : {REFINE_EXE}")
print(f"MIN_WALL_LEN   : {MIN_WALL_LEN}")
print(f"TWICE_MATCHING : {TWICE_MATCHING}")
print("====================================")

# ===================== 执行 refine =====================
cmd = [
    sys.executable, "-u", "script_refine.py",
    "--cage_pred", str(PRED_ROOT),
    "--las_dir", str(LAS_DIR),
    "--matrix_dir", str(MATRIX_DIR),
    "--output_dir", str(OUTPUT_DIR),
    "--cage_refine_executable", str(REFINE_EXE),
    "--min_wall_len", str(MIN_WALL_LEN),
]

if TWICE_MATCHING:
    cmd.append("--twice_matching")

log_file = OUTPUT_DIR / "refine.log"

print(f"[RUN] {' '.join(cmd)}")

with open(log_file, "w", encoding="utf-8") as log_f:
    subprocess.run(
        cmd,
        stdout=log_f,
        stderr=subprocess.STDOUT,
        check=True
    )

print("Refine finished.")