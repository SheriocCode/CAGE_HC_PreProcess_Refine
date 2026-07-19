# python 3.10.x
# pip install "laspy[lazrs]"

import laspy
import subprocess
from pathlib import Path
# # -*- coding: utf-8 -*-
# import os
# import subprocess

# CC_EXE = r"E:\develop\CloudCompare\CloudCompare.exe"
# INPUT_LAS = r"./data/baolilinyuxi_res_uf_RS10_2.las"
# OUTPUT_LAS = r"./data/output.las"

# SPATIAL = 0.01 # 下采样间距：0.01m

# os.makedirs(os.path.dirname(OUTPUT_LAS), exist_ok=True)

# def downsample_single_las():
#     cmd = [
#         CC_EXE,
#         "-SILENT",
#         "-AUTO_SAVE", "OFF",
#         "-O", INPUT_LAS,
#         "-SS", "SPATIAL", str(SPATIAL),
#         "-C_EXPORT_FMT", "LAS",
#         "-SAVE_CLOUDS", "FILE", OUTPUT_LAS
#     ]

#     result = subprocess.run(
#         cmd,
#         stdout=subprocess.PIPE,
#         stderr=subprocess.PIPE,
#         encoding="utf-8",
#         errors="ignore"
#     )

#     if result.returncode == 0 and os.path.exists(OUTPUT_LAS):
#         print(f"抽稀成功：{OUTPUT_LAS}")
#     else:
#         print("抽稀失败")
#         print(result.stderr[:500])

# if __name__ == "__main__":
#     # downsample_single_las()

CC_PATH = r"E:\develop\CloudCompare\CloudCompare.exe"

def laz_to_las(laz, las):
    laspy.read(laz).write(las, do_compress=False)

def downsample_las(in_las, out_las, spacing=0.01):
    subprocess.run([
        CC_PATH, "-SILENT", "-AUTO_SAVE", "OFF",
        "-O", in_las,
        "-SS", "SPATIAL", str(spacing),
        "-C_EXPORT_FMT", "LAS",
        "-SAVE_CLOUDS", "FILE", out_las
    ], check=True)

# ===== 使用 =====
laz_to_las("data/baolilinyuxi_res_uf_RS10_2.laz", "temp.las")
downsample_las("temp.las", "baolilinyuxi_res_uf_RS10_2_sample001.las", spacing=0.01)