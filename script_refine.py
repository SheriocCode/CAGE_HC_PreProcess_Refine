import os
import sys
import logging
import argparse
import numpy as np
from pathlib import Path

from Refine.CAGERefine import CAGERefine

logger = logging.getLogger(__name__)


def setup_logging(output_dir):
    log_file = Path(output_dir) / "refine.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(log_file, mode='w', encoding='utf-8')
        ]
    )



def read_obj(path: str):
    logger.debug(f"Reading OBJ file: {path}")
    with open(path, 'r', encoding='utf-8') as f:
        lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith('#')]

    verts = []
    for ln in lines:
        parts = ln.split()
        if parts[0] == 'v':
            x, y, z = map(float, parts[1:4])
            verts.append((x, y, z))
    verts = np.array(verts, dtype=float)

    faces = []
    for ln in lines:
        parts = ln.split()
        if parts[0] == 'f':
            idxs = []
            for p in parts[1:]:
                v_idx_str = p.split('/')[0]
                if v_idx_str == '':
                    continue
                i = int(v_idx_str)
                if i < 0:
                    i = len(verts) + i + 1
                idxs.append(i - 1)
            if idxs:
                faces.append(idxs)

    return verts, faces

def export_obj(filename, vertices, faces):
    logger.debug(f"Exporting OBJ file: {filename}")
    with open(filename, 'w') as f:
        for vertex in vertices:
            f.write(f"v {vertex[0]} {vertex[1]} {vertex[2]}\n")
        for face in faces:
            f.write("f")
            for idx in face:
                f.write(f" {idx + 1}")
            f.write("\n")

def obj_to_dxf(obj_file, dxf_file):
    logger.debug(f"Converting OBJ to DXF: {obj_file} -> {dxf_file}")
    verts, faces = read_obj(obj_file)
    with open(dxf_file, 'w') as f:
        f.write("0\nSECTION\n2\nHEADER\n0\nENDSEC\n")
        f.write("0\nSECTION\n2\nTABLES\n0\nENDSEC\n")
        f.write("0\nSECTION\n2\nBLOCKS\n0\nENDSEC\n")
        f.write("0\nSECTION\n2\nENTITIES\n")
        for face in faces:
            if len(face) < 2:
                continue
            for i in range(len(face)):
                v1 = verts[face[i]]
                v2 = verts[face[(i + 1) % len(face)]]
                f.write("0\nLINE\n8\n0\n")
                f.write(f"10\n{v1[0]}\n20\n{v1[1]}\n30\n{v1[2]}\n")
                f.write(f"11\n{v2[0]}\n21\n{v2[1]}\n31\n{v2[2]}\n")
        f.write("0\nENDSEC\n0\nEOF")

def get_real_floorplan(obj_file, rotation, z=0, output_dir=""):
    verts, faces = read_obj(obj_file)
    try:
        inverse_rotation = np.linalg.inv(rotation)
        for i in range(verts.shape[0]):
            v_homogeneous = np.array([verts[i, 0], verts[i, 1], 1])
            v_rotated = inverse_rotation @ v_homogeneous
            verts[i, 0:3] = v_rotated[0:2].tolist() + [z]
    except np.linalg.LinAlgError:
        logger.error("Rotation matrix is singular and cannot be inverted.")
    filename = Path(obj_file).stem
    export_obj(os.path.join(output_dir, filename + "_real_floorplan.obj"), verts, faces)
    return verts, faces

def batch_process(obj_dir, las_dir, matrix_dir, output_dir):
    logger.info(f"Starting batch process on OBJ directory: {obj_dir}")
    folder_path = Path(obj_dir)
    obj_files = list(folder_path.glob("*.obj"))
    for obj_file in obj_files:
        filename = obj_file.stem
        las_file = os.path.join(las_dir, f"{filename}.las")
        matrix_file = os.path.join(matrix_dir, f"{filename}.txt")
        logger.debug(f"Processing: {obj_file}")
        if not os.path.exists(matrix_file):
            logger.warning(f"Matrix file missing: {matrix_file}, skipping.")
            continue
        T = np.loadtxt(matrix_file)
        get_real_floorplan(str(obj_file), T, 0, output_dir)

def parse_args():
    parser = argparse.ArgumentParser(description="CAGE Refine Script")

    parser.add_argument("--cage_pred", type=str, required=True)
    parser.add_argument("--las_dir", type=str, required=True)
    parser.add_argument("--matrix_dir", type=str, required=True)
    parser.add_argument("--output_dir", type=str, required=True)

    parser.add_argument("--cage_refine_executable", type=str, default="./bin/CAGERefine.exe")
    parser.add_argument("--min_wall_len", type=float, default=0.2)

    parser.add_argument(
        "--twice_matching",
        action="store_true",
        help="Enable twice matching (default: False)"
    )
    parser.add_argument(
        "--wall_cut",
        action="store_true",
        help="Enable wall cut (default: False)"
    )

    return parser.parse_args()


def main():
    args = parse_args()
    CAGE_PRED = args.cage_pred
    LAS_DIR = args.las_dir
    MATRIX_DIR = args.matrix_dir
    OUTPUT_DIR = args.output_dir
    CAGE_REFINE_EXECUTABLE = args.cage_refine_executable
    MIN_WALL_LEN = args.min_wall_len
    TWICE_MATCHING = args.twice_matching
    WALL_CUT = args.wall_cut

    # 创建输出目录 & 配置日志
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    setup_logging(OUTPUT_DIR)
    real_floorplan_dir = os.path.join(OUTPUT_DIR, "real_floorplans")
    refine_dir = os.path.join(OUTPUT_DIR, "refine")
    os.makedirs(real_floorplan_dir, exist_ok=True)
    os.makedirs(refine_dir, exist_ok=True)

    # 批处理生成真实平面图
    batch_process(CAGE_PRED, LAS_DIR, MATRIX_DIR, real_floorplan_dir)

    # 调用 CAGERefine
    cage_refine = CAGERefine(CAGE_REFINE_EXECUTABLE)
    for obj_file in Path(real_floorplan_dir).glob("*_real_floorplan.obj"):
        filename = obj_file.stem.replace("_real_floorplan", "")
        las_file = os.path.join(LAS_DIR, f"{filename}.las")
        mesh_file = str(obj_file)
        output_file = refine_dir
        try:
            cage_refine.run(
                input_file=las_file,
                output_file=output_file,
                mesh_file=mesh_file,
                min_wall_len=MIN_WALL_LEN,
                twice_matching=TWICE_MATCHING,
                wall_cut=int(WALL_CUT),
                min_wall_points=100,
                wall_id=1,
                surface_grow_threshold=0.05
            )
            unrefined_obj_file = os.path.join(refine_dir, filename, "res", "origin.obj")
            unrefined_dxf_file = os.path.join(refine_dir, filename, "res", "origin.dxf")
            if os.path.exists(unrefined_obj_file):
                obj_to_dxf(unrefined_obj_file, unrefined_dxf_file)

            refined_obj_file = os.path.join(refine_dir, filename, "res", "res.obj")
            refined_dxf_file = os.path.join(refine_dir, filename, "res", "res.dxf")
            if os.path.exists(refined_obj_file):
                obj_to_dxf(refined_obj_file, refined_dxf_file)

        except RuntimeError as e:
            logger.error(f"Error processing {filename}: {e}")

    logger.info(f"[SUCCESS] Execution completed! Output directory: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()