import argparse
from Evaluator import  Evaluator_SceneCAD
import numpy as np
import os
from pathlib import Path

num = 1

def normalize_polygons(gt_polygons, pred_polygons, size = 256):
    all_polygons = gt_polygons + pred_polygons
    min_x = min([poly[:, 0].min() for poly in all_polygons])
    min_y = min([poly[:, 1].min() for poly in all_polygons])
    max_x = max([poly[:, 0].max() for poly in all_polygons])
    max_y = max([poly[:, 1].max() for poly in all_polygons])
    scale = max(max_x - min_x, max_y - min_y)
    normalized_gt_polygons = []
    normalized_pred_polygons = []
    for poly in gt_polygons:
        norm_poly = (poly - np.array([min_x, min_y])) / scale * size
        normalized_gt_polygons.append(np.round(norm_poly).astype(np.int32))
    for poly in pred_polygons:
        norm_poly = (poly - np.array([min_x, min_y])) / scale * size
        normalized_pred_polygons.append(np.round(norm_poly).astype(np.int32))
    return normalized_gt_polygons, normalized_pred_polygons

def normalize_polygons_float(gt_polygons, pred_polygons, corner_metric_dis=0.05, size = 256):
    all_polygons = gt_polygons + pred_polygons
    min_x = min([poly[:, 0].min() for poly in all_polygons])
    min_y = min([poly[:, 1].min() for poly in all_polygons])
    max_x = max([poly[:, 0].max() for poly in all_polygons])
    max_y = max([poly[:, 1].max() for poly in all_polygons])
    scale = max(max_x - min_x, max_y - min_y)
    normalized_gt_polygons = []
    normalized_pred_polygons = []
    for poly in gt_polygons:
        norm_poly = (poly - np.array([min_x, min_y])) / scale * size
        normalized_gt_polygons.append(norm_poly.astype(np.float32))
    for poly in pred_polygons:
        norm_poly = (poly - np.array([min_x, min_y])) / scale * size
        normalized_pred_polygons.append(norm_poly.astype(np.float32))
    
    corner_metric_dis = corner_metric_dis / scale * size
    return normalized_gt_polygons, normalized_pred_polygons, corner_metric_dis, scale, min_x, min_y

# 读取obj文件，v开头表示顶点，f开头表示面
def read_obj(file_path):
    vertices = []
    faces = []
    with open(file_path, 'r') as file:
        for line in file:
            if line.startswith('v '):
                vertices.append(list(map(float, line.strip().split()[1:])))
            elif line.startswith('f '):
                face = [int(idx.split('/')[0]) - 1 for idx in line.strip().split()[1:]]
                faces.append(face)

    # polygons每一行存放一个面的顶点二维坐标
    polygons = []
    for poly in faces:
        # 确保 poly 是 numpy 数组，且类型为 int32
        polygon = []
        for i in poly:
            polygon.append(vertices[i][:2])

        polygons.append(np.array(polygon, dtype=np.float32))


    return vertices, faces, polygons

def polygons_from_vertices_faces(vertices, faces):
    """从 OBJ 顶点/面索引构建二维 polygon 列表。"""
    polygons = []
    for face in faces:
        polygon = [vertices[i][:2] for i in face]
        polygons.append(np.array(polygon, dtype=np.float32))
    return polygons

def transform_vertices_to_real_floorplan(vertices, rotation, z=0):
    """
    将 cage_pred 的像素/归一化坐标转换到真实平面图坐标系。

    该逻辑等价于 script_refine.py::get_real_floorplan 中 refine 前的坐标变换，
    但只在 eval 内部完成，不依赖 CAGERefine，也不需要生成 refine/*/res/origin.obj。
    """
    verts = np.array(vertices, dtype=np.float64)
    inverse_rotation = np.linalg.inv(rotation)
    for i in range(verts.shape[0]):
        v_homogeneous = np.array([verts[i, 0], verts[i, 1], 1], dtype=np.float64)
        v_rotated = inverse_rotation @ v_homogeneous
        verts[i, 0:3] = [v_rotated[0], v_rotated[1], z]
    return verts

def read_obj_as_real_floorplan(obj_path, matrix_path, z=0):
    """读取 cage_pred OBJ，并使用对应矩阵转换为真实平面图 polygon。"""
    vertices, faces, _ = read_obj(obj_path)
    rotation = np.loadtxt(matrix_path)
    real_vertices = transform_vertices_to_real_floorplan(vertices, rotation, z=z)
    return real_vertices, faces, polygons_from_vertices_faces(real_vertices, faces)

def evaluate_polygons(gt_polygons, pred_polygons, threshold=0.02, size=2560, match_output_path=None):
    gt_polygons, pred_polygons, corner_metric_dis, scale, offset_x, offset_y = normalize_polygons_float(gt_polygons, pred_polygons, threshold, size=size)
    evaluator = Evaluator_SceneCAD()
    if (corner_metric_dis < 1):
        corner_metric_dis = 1
    return evaluator.get_quantitative_float(gt_polys=gt_polygons, pred_polys=pred_polygons, scale=scale,
                                           ignore_mask_region=None, img_size=(size, size),
                                           corner_metric_dis=corner_metric_dis,
                                           threshold_original=threshold, match_output_path=match_output_path,
                                           offset_x=offset_x, offset_y=offset_y)

# gt:xx.obj pred:xx.obj
def evaluate_models(ground_truth_model_path, predicted_model_path, threshold=0.02, size=2560, match_output_path=None):
    # 读取预测模型和真实模型
    pred_vertices, pred_faces, pred_polygons = read_obj(predicted_model_path)
    gt_vertices, gt_faces, gt_polygons = read_obj(ground_truth_model_path)
    
    # 把pred_polygons和gt_polygons的坐标放大1000倍
    # pred_polygons = [poly * 1000 for poly in pred_polygons]
    # gt_polygons = [poly * 1000 for poly in gt_polygons]
    # 计算评估指标
    results = evaluate_polygons(gt_polygons, pred_polygons, threshold=threshold, size=size, match_output_path=match_output_path)
    # print("Evaluation Results:")
    # for metric, value in results.items():
    #     print(f"{metric}: {value}")
    
    return results

def evaluate_models_with_optional_transform(ground_truth_model_path, predicted_model_path, matrix_path=None, threshold=0.02, size=2560, match_output_path=None):
    """
    评估单个预测 OBJ。

    - matrix_path=None：直接按 predicted_model_path 中的坐标评估。
    - matrix_path!=None：先将 cage_pred 坐标转换到 real_floorplan 坐标系再评估，
      用于不运行 refine 时计算 pred/origin 指标。
    """
    _, _, gt_polygons = read_obj(ground_truth_model_path)
    if matrix_path:
        _, _, pred_polygons = read_obj_as_real_floorplan(predicted_model_path, matrix_path)
    else:
        _, _, pred_polygons = read_obj(predicted_model_path)
    return evaluate_polygons(gt_polygons, pred_polygons, threshold=threshold, size=size, match_output_path=match_output_path)

# gt:xx.json pred:xx.obj
# def evaluate_models_by_json(gt_path, pred_path, size=256):



def write_metric_block(f, title, results_by_name):
    f.write(f"{title}:\n")
    for metric, value in results_by_name.items():
        f.write(f"{metric}: {value}\n")
    f.write("\n")

def evaluate_refine_floorplan(gt_dir, cage_refine_dir, threshold=0.02, size=256, out_file="eval.txt", match_output_dir=None):
    print(f'args size: {size}')
    out_dir = os.path.dirname(out_file)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # 如果提供了 match_output_dir，确保 origin/ 和 refined/ 子目录存在
    if match_output_dir:
        match_origin_dir = os.path.join(match_output_dir, "origin")
        match_refined_dir = os.path.join(match_output_dir, "refined")
        os.makedirs(match_origin_dir, exist_ok=True)
        os.makedirs(match_refined_dir, exist_ok=True)

    # 清空eval文件
    with open(out_file, "w") as f:
        f.write("")
    # 读取文件夹下所有的子文件夹，进行try-catch，如果出现无法打开的文件，则跳过
    # 分别存储res1和res2之和
    origin_sum = {}
    refine_sum = {}
    num = 0
    for filename in os.listdir(cage_refine_dir):
        if os.path.isdir(os.path.join(cage_refine_dir, filename)):
            try:
                print(f"Evaluating {filename}...")
                origin_json_path = os.path.join(match_origin_dir, f"{filename}.json") if match_output_dir else None
                refined_json_path = os.path.join(match_refined_dir, f"{filename}.json") if match_output_dir else None
                origin_res = evaluate_models(f"{gt_dir}/{filename}_GT.obj", f"{cage_refine_dir}/{filename}/res/origin.obj",
                                             threshold=threshold, size=size, match_output_path=origin_json_path)
                refine_res = evaluate_models(f"{gt_dir}/{filename}_GT.obj", f"{cage_refine_dir}/{filename}/res/res.obj",
                                             threshold=threshold, size=size, match_output_path=refined_json_path)
                origin_sum = {k: origin_sum.get(k, 0) + v for k, v in origin_res.items()}
                refine_sum = {k: refine_sum.get(k, 0) + v for k, v in refine_res.items()}
                # 将结果写入文件
                with open(out_file, "a") as f:
                    f.write(f"Evaluation Results for {filename}:\n")
                    write_metric_block(f, "origin", origin_res)
                    write_metric_block(f, "refine", refine_res)
                    f.write("=====================================\n")
                    num = num + 1
            except Exception as e:
                print(f"Error processing {filename}: {e}")

    # 分别计算平均值并写入文件
    print(num)
    with open(out_file, "a") as f:
        f.write(f"Average Evaluation Results ({num} samples):\n")
        if num == 0:
            f.write("No valid samples.\n")
            return
        for metric in origin_sum.keys():
            avg_origin = (origin_sum[metric]) / num
            avg_refine = (refine_sum[metric]) / num
            f.write(f"origin/{metric}: {avg_origin}\n")
            f.write(f"refine/{metric}: {avg_refine}\n")
            print(f"origin/{metric}: {avg_origin}")
            print(f"refine/{metric}: {avg_refine}")
        f.write("\n")

def evaluate_pred_floorplan(gt_dir, pred_dir, matrix_dir=None, threshold=0.02, size=256, out_file="eval.txt", match_output_dir=None):
    """
    直接评估 cage_pred 预测结果，不经过 CAGERefine。

    pred_dir: cage_pred OBJ 目录，文件名形如 {sample}.obj。
    matrix_dir: 可选 R 矩阵目录，提供 {sample}.txt 时会先执行 real_floorplan 坐标变换。
    match_output_dir: 可选，若提供则在 {match_output_dir}/{sample}.json 导出每场景的顶点匹配详情。
    """
    print(f'args size: {size}')
    out_dir = os.path.dirname(out_file)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with open(out_file, "w") as f:
        f.write("")

    # 如果提供了 match_output_dir，确保 pred 子目录存在
    if match_output_dir:
        os.makedirs(match_output_dir, exist_ok=True)

    pred_sum = {}
    num = 0
    for obj_path in sorted(Path(pred_dir).glob("*.obj")):
        filename = obj_path.stem
        gt_path = os.path.join(gt_dir, f"{filename}_GT.obj")
        matrix_path = os.path.join(matrix_dir, f"{filename}.txt") if matrix_dir else None
        json_path = os.path.join(match_output_dir, f"{filename}.json") if match_output_dir else None
        try:
            if not os.path.exists(gt_path):
                raise FileNotFoundError(f"GT file missing: {gt_path}")
            if matrix_path and not os.path.exists(matrix_path):
                raise FileNotFoundError(f"Matrix file missing: {matrix_path}")

            print(f"Evaluating {filename}...")
            pred_res = evaluate_models_with_optional_transform(gt_path, str(obj_path), matrix_path=matrix_path,
                                                              threshold=threshold, size=size,
                                                              match_output_path=json_path)
            pred_sum = {k: pred_sum.get(k, 0) + v for k, v in pred_res.items()}
            with open(out_file, "a") as f:
                f.write(f"Evaluation Results for {filename}:\n")
                write_metric_block(f, "pred", pred_res)
                f.write("=====================================\n")
            num += 1
        except Exception as e:
            print(f"Error processing {filename}: {e}")

    print(num)
    with open(out_file, "a") as f:
        f.write(f"Average Evaluation Results ({num} samples):\n")
        if num == 0:
            f.write("No valid samples.\n")
            return
        for metric in pred_sum.keys():
            avg_pred = pred_sum[metric] / num
            f.write(f"pred/{metric}: {avg_pred}\n")
            print(f"pred/{metric}: {avg_pred}")
        f.write("\n")

def evaluate_floorplan(gt_dir, pred_dir, threshold=0.02, size=256, out_file="eval.txt", mode="auto", matrix_dir=None, match_output_dir=None):
    """兼容入口：mode=refine 评估 origin/res；mode=pred 直接评估 cage_pred。"""
    if mode == "auto":
        has_obj = any(Path(pred_dir).glob("*.obj"))
        mode = "pred" if has_obj else "refine"

    if mode == "pred":
        evaluate_pred_floorplan(gt_dir, pred_dir, matrix_dir=matrix_dir, threshold=threshold, size=size,
                                out_file=out_file, match_output_dir=match_output_dir)
    elif mode == "refine":
        evaluate_refine_floorplan(gt_dir, pred_dir, threshold=threshold, size=size,
                                  out_file=out_file, match_output_dir=match_output_dir)
    else:
        raise ValueError(f"Unsupported eval mode: {mode}")

def main():
    evaluate_floorplan('./output_1024_all/GT', './output_1024_all/refine', threshold=0.02, size=1024, mode="refine")

def main_arg():
    parser = argparse.ArgumentParser()
    parser.add_argument("--gt_dir", type=str, required=True, help="GT 目录")
    parser.add_argument("--pred_dir", type=str, required=True, help="预测结果目录")
    parser.add_argument("--threshold", type=float, default=0.5, help="阈值")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--out_file", type=str, default="eval.txt", help="评估结果输出文件")
    parser.add_argument("--mode", type=str, default="auto", choices=["auto", "refine", "pred"],
                        help="评估模式：refine 读取 refine/{name}/res/origin.obj 和 res.obj；pred 直接读取 cage_pred/*.obj")
    parser.add_argument("--matrix_dir", type=str, default=None,
                        help="pred 模式下可选的矩阵目录 R，用于将 cage_pred 坐标转换到 real_floorplan 坐标系")
    parser.add_argument("--match_output_dir", type=str, default=None,
                        help="可选的顶点匹配 JSON 输出目录，每场景生成 {name}.json")

    args = parser.parse_args()
    print("====== Arguments ======")
    for k, v in vars(args).items():
        print(f"{k:12s}: {v}")
    print("======================")
    
    evaluate_floorplan(args.gt_dir, args.pred_dir, threshold=args.threshold, size=args.size,
                       out_file=args.out_file, mode=args.mode, matrix_dir=args.matrix_dir,
                       match_output_dir=args.match_output_dir)

if __name__ == '__main__':
    # main()
    main_arg()
