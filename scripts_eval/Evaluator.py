"""
This is a hack implementation for evaluation on SceneCAD

Mostly copy-paste from Evaluator.py (from MonteFloor) with small modification
"""

import json
import os
import torch
import matplotlib.pyplot as plt
import cv2
import numpy as np
from scipy.spatial import Delaunay
import os
import shapely
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString

corner_metric_thresh = 50
angle_metric_thresh = 20

# corner_metric_dis = 5 # 5 cm
angle_metric = 5 # 5 degree



# colormap_255 = [[i, i, i] for i in range(40)]

class Evaluator_SceneCAD():
    def get_quantitative_float(self, gt_polys, ignore_mask_region, corner_metric_dis, scale,
                               pred_polys=None, masks_list=None, img_size=(256, 256),
                               dataset_type="s3d", threshold_original=None, match_output_path=None,
                               offset_x=None, offset_y=None):
        """
        Float precision version of get_quantitative.
        IoU matching is still done via rasterization (masks), but Corner and Angle metrics use float coordinates.

        Args:
            threshold_original: 原始阈值（真实世界单位，如 0.02 表示 2cm），用于导出 JSON 时记录。
            match_output_path: 若不为 None，将顶点匹配详情导出为 JSON 文件到此路径。
            offset_x: 归一化前减去的 min_x，用于反归一化回原始世界坐标。
            offset_y: 归一化前减去的 min_y。
        """
        
        # 内部函数：计算房间有效性（主要用于检测预测是否重叠）
        # 这里必须使用 Mask，所以依然基于栅格图像
        def get_room_metric():
            pred_overlaps = [False] * len(pred_room_map_list)

            for pred_ind1 in range(len(pred_room_map_list) - 1):
                pred_map1 = pred_room_map_list[pred_ind1]

                for pred_ind2 in range(pred_ind1 + 1, len(pred_room_map_list)):
                    pred_map2 = pred_room_map_list[pred_ind2]

                    if dataset_type == "s3d":
                        kernel = np.ones((5, 5), np.uint8)
                    else:
                        kernel = np.ones((3, 3), np.uint8)

                    pred_map1_er = cv2.erode(pred_map1, kernel)
                    pred_map2_er = cv2.erode(pred_map2, kernel)

                    intersection = (pred_map1_er + pred_map2_er) == 2
                    intersection_area = np.sum(intersection)

                    if intersection_area >= 1:
                        pred_overlaps[pred_ind1] = True
                        pred_overlaps[pred_ind2] = True

            room_metric = [np.bool_((1 - pred_overlaps[ind]) * pred2gt_exists[ind]) for ind in range(len(pred_polys))]
            return room_metric

        # 内部函数：角点度量 (直接使用 float 坐标)
        def get_corner_metric():
            room_corners_metric = []
            corner_dis = 0
            corner_match_details = []  # 每个房间对的顶点匹配详情

            for pred_poly_ind, gt_poly_ind in enumerate(pred2gt_indices):
                p_poly = pred_polys[pred_poly_ind]
                p_poly_corner_metrics = [False] * p_poly.shape[0]

                room_info = {
                    "pred_index": pred_poly_ind,
                    "gt_index": gt_poly_ind if gt_poly_ind != -1 else None,
                    "room_valid": False,
                    "gt_vertices": [],
                    "pred_vertices": p_poly.tolist(),
                    "gt_to_pred_matches": [],
                    "pred_vertex_matched": [False] * p_poly.shape[0],
                }
                
                # 如果房间本身无效（重叠或未匹配），则所有角点均无效
                if not room_metric[pred_poly_ind]:
                    room_corners_metric += p_poly_corner_metrics
                    corner_match_details.append(room_info)
                    continue

                room_info["room_valid"] = True
                gt_poly = gt_polys[gt_poly_ind]
                room_info["gt_vertices"] = gt_poly.tolist()

                # 对 GT 的每个角点，寻找最近的 Pred 角点
                # 这里使用的是 float32 的 np.linalg.norm，精度更高
                for v_idx, v in enumerate(gt_poly):
                    v_dists = np.linalg.norm(v[None,:] - p_poly, axis=1, ord=2)
                    v_min_dist_ind = np.argmin(v_dists)
                    v_min_dist = float(v_dists[v_min_dist_ind])

                    match_entry = {
                        "gt_vertex_idx": v_idx,
                        "gt_vertex": v.tolist(),
                        "nearest_pred_idx": int(v_min_dist_ind),
                        "nearest_pred_vertex": p_poly[v_min_dist_ind].tolist(),
                        "distance": v_min_dist,
                    }

                    if not p_poly_corner_metrics[v_min_dist_ind]:
                        # corner_metric_dis 依然生效，但比较的是浮点距离
                        v_tp = v_min_dist <= corner_metric_dis
                        p_poly_corner_metrics[v_min_dist_ind] = v_tp
                        match_entry["matched"] = bool(v_tp)
                        room_info["pred_vertex_matched"][v_min_dist_ind] = bool(v_tp)
                        if v_tp:
                            corner_dis += v_min_dist
                        else:
                            corner_dis += 0.5
                    else:
                        # 该 pred 顶点已被前面的 GT 顶点占用
                        match_entry["matched"] = False
                        match_entry["skipped"] = True

                    room_info["gt_to_pred_matches"].append(match_entry)

                room_corners_metric += p_poly_corner_metrics
                corner_match_details.append(room_info)

            return room_corners_metric, corner_dis, corner_match_details

        # 内部函数：角度度量 (直接使用 float 坐标)
        def get_angle_metric():
            # 向量计算辅助函数
            def get_line_vector(p1, p2):
                p1 = np.concatenate((p1, np.array([1])))
                p2 = np.concatenate((p2, np.array([1])))

                line_vector = -np.cross(p1, p2)

                return line_vector

            # 计算多边形方向（顺时针/逆时针）
            def get_poly_orientation(my_poly):
                angles_sum = 0
                for v_ind, _ in enumerate(my_poly):
                    if v_ind < len(my_poly) - 1:
                        v_sides = my_poly[[v_ind - 1, v_ind, v_ind, v_ind + 1], :]
                    else:
                        v_sides = my_poly[[v_ind - 1, v_ind, v_ind, 0], :]

                    v1_vector = get_line_vector(v_sides[0], v_sides[1])     
                    v1_vector = v1_vector / (np.linalg.norm(v1_vector, ord=2) + 1e-6) # 增加 epsilon 防除零
                    v2_vector = get_line_vector(v_sides[2], v_sides[3])
                    v2_vector = v2_vector / (np.linalg.norm(v2_vector, ord=2) + 1e-6)

                    orientation = (v_sides[1, 1] - v_sides[0, 1]) * (v_sides[3, 0] - v_sides[1, 0]) - \
                                  (v_sides[3, 1] - v_sides[1, 1]) * (v_sides[1, 0] - v_sides[0, 0])

                    v1_vector_2d = v1_vector[:2] / (v1_vector[2] + 1e-6)
                    v2_vector_2d = v2_vector[:2] / (v2_vector[2] + 1e-6)

                    v1_vector_2d = v1_vector_2d / (np.linalg.norm(v1_vector_2d, ord=2) + 1e-6)
                    v2_vector_2d = v2_vector_2d / (np.linalg.norm(v2_vector_2d, ord=2) + 1e-6)

                    angle_cos = v1_vector_2d.dot(v2_vector_2d)
                    angle_cos = np.clip(angle_cos, -1, 1)

                    angle = np.sign(orientation) * np.abs(np.arccos(angle_cos))
                    angle_degree = angle * 180 / np.pi

                    angles_sum += angle_degree

                return np.sign(angles_sum)

            def get_angle_v_sides(inp_v_sides, poly_orient):
                v1_vector = get_line_vector(inp_v_sides[0], inp_v_sides[1])
                v1_vector = v1_vector / (np.linalg.norm(v1_vector, ord=2) + 1e-6)
                v2_vector = get_line_vector(inp_v_sides[2], inp_v_sides[3])
                v2_vector = v2_vector / (np.linalg.norm(v2_vector, ord=2) + 1e-6)

                orientation = (inp_v_sides[1, 1] - inp_v_sides[0, 1]) * (inp_v_sides[3, 0] - inp_v_sides[1, 0]) - \
                              (inp_v_sides[3, 1] - inp_v_sides[1, 1]) * (inp_v_sides[1, 0] - inp_v_sides[0, 0])

                v1_vector_2d = v1_vector[:2] / (v1_vector[2]+ 1e-6)
                v2_vector_2d = v2_vector[:2] / (v2_vector[2]+ 1e-6)

                v1_vector_2d = v1_vector_2d / (np.linalg.norm(v1_vector_2d, ord=2) + 1e-6)
                v2_vector_2d = v2_vector_2d / (np.linalg.norm(v2_vector_2d, ord=2) + 1e-6)

                angle_cos = v1_vector_2d.dot(v2_vector_2d)
                angle_cos = np.clip(angle_cos, -1, 1)

                angle = poly_orient * np.sign(orientation) * np.arccos(angle_cos)
                angle_degree = angle * 180 / np.pi

                return angle_degree

            room_angles_metric = []
            for pred_poly_ind, gt_poly_ind in enumerate(pred2gt_indices):
                p_poly = pred_polys[pred_poly_ind][:-1] # Last vertex = First vertex

                p_poly_angle_metrics = [False] * p_poly.shape[0]
                if not room_metric[pred_poly_ind]:
                    room_angles_metric += p_poly_angle_metrics
                    continue

                gt_poly = gt_polys[gt_poly_ind][:-1]

                # for v in p_poly:
                #     v_dists = np.linalg.norm(v[None,:] - gt_poly, axis=1, ord=2)
                #     v_min_dist = np.min(v_dists)
                #
                #     v_tp = v_min_dist <= 10
                #     room_corners_metric.append(v_tp)

                gt_poly_orient = get_poly_orientation(gt_poly)
                p_poly_orient = get_poly_orientation(p_poly)

                for v_gt_ind, v in enumerate(gt_poly):
                    v_dists = np.linalg.norm(v[None,:] - p_poly, axis=1, ord=2)
                    v_ind = np.argmin(v_dists)
                    v_min_dist = v_dists[v_ind]

                    if v_min_dist > corner_metric_thresh:
                        # room_angles_metric.append(False)
                        continue

                    if v_ind < len(p_poly) - 1:
                        v_sides = p_poly[[v_ind - 1, v_ind, v_ind, v_ind + 1], :]
                    else:
                        v_sides = p_poly[[v_ind - 1, v_ind, v_ind, 0], :]

                    v_sides = v_sides.reshape((4,2))
                    pred_angle_degree = get_angle_v_sides(v_sides, p_poly_orient)

                    # Note: replacing some variables with values from the g.t. poly

                    if v_gt_ind < len(gt_poly) - 1:
                        v_sides = gt_poly[[v_gt_ind - 1, v_gt_ind, v_gt_ind, v_gt_ind + 1], :]
                    else:
                        v_sides = gt_poly[[v_gt_ind - 1, v_gt_ind, v_gt_ind, 0], :]

                    v_sides = v_sides.reshape((4, 2))
                    gt_angle_degree = get_angle_v_sides(v_sides, gt_poly_orient)

                    angle_metric = np.abs(pred_angle_degree - gt_angle_degree)

                    # room_angles_metric.append(angle_metric < 5)
                    p_poly_angle_metrics[v_ind] = angle_metric <= angle_metric_thresh

                    # if angle_metric > 5:
                    #     print(v_gt_ind, angle_metric)
                    #     print(pred_angle_degree, gt_angle_degree)
                    #     input("?")


                room_angles_metric += p_poly_angle_metrics

            # 校验
            # for am, cm in zip(room_angles_metric, corner_metric):
            #     # 角点如果不匹配，角度必然不能匹配
            #     # 注意：这里 am 为 True 的前提是 cm 为 True
            #     # 但原代码允许 logic 存在差异，这里保持原样 assertion
            #     assert not (cm == False and am == True), "cm: %d am: %d" %(cm, am)

            return room_angles_metric

        # ----------------------------------------------------
        # 主逻辑开始
        # ----------------------------------------------------

        def poly_map_sort_key(x):
            return np.sum(x[1]) # 按面积排序

        h, w = img_size

        # 1. 准备 GT Masks (用于 IoU 和排序)
        gt_room_map_list = []
        for room_ind, poly in enumerate(gt_polys):
            room_map = np.zeros((h, w))
            # fillPoly 必须使用整数坐标
            poly_int = np.array(poly).astype(np.int32)
            cv2.fillPoly(room_map, [poly_int], color=1.)
            gt_room_map_list.append(room_map)

        # 2. 对 GT 进行排序
        # 获取排序索引

        gt_polys_sorted_indcs = [i[0] for i in sorted(enumerate(gt_room_map_list), key=poly_map_sort_key, reverse=True)]

        # 同步重排浮点多边形列表 (关键步骤)
        gt_polys = [gt_polys[ind] for ind in gt_polys_sorted_indcs]
        # 同步重排 Mask 列表
        gt_room_map_list = [gt_room_map_list[ind] for ind in gt_polys_sorted_indcs]

        # 3. 准备 Pred Masks
        if pred_polys is not None:
            pred_room_map_list = []
            for room_ind, poly in enumerate(pred_polys):
                room_map = np.zeros((h, w))
                # fillPoly 必须使用整数坐标
                poly_int = np.array(poly).astype(np.int32)
                cv2.fillPoly(room_map, [poly_int], color=1.)
                pred_room_map_list.append(room_map)
        else:
            pred_room_map_list = masks_list
            # 注意：如果 masks_list 也是 None，这里会出错，保持原逻辑假设

        # 4. IoU 匹配 (逻辑保持不变，依然依靠 Mask 计算)
        gt2pred_indices = [-1] * len(gt_polys)
        gt2pred_exists = [False] * len(gt_polys)

        best_iou_global = 0 # 记录用于返回的最好 IOU (虽然通常只返回 matched 的，参考原码)

        for gt_ind, gt_map in enumerate(gt_room_map_list):
            best_iou = 0.
            best_ind = -1
            for pred_ind, pred_map in enumerate(pred_room_map_list):
                intersection = (pred_map + gt_map) == 2
                union = (pred_map + gt_map) >= 1
                iou = np.sum(intersection) / (np.sum(union) + 1)

                if iou > best_iou and iou > 0.5:
                    best_iou = iou
                    best_ind = pred_ind
            
            if best_iou > best_iou_global:
                best_iou_global = best_iou

            gt2pred_indices[gt_ind] = best_ind
            gt2pred_exists[gt_ind] = best_ind != -1

        # 反向索引
        pred2gt_exists = [True if pred_ind in gt2pred_indices else False for pred_ind, _ in enumerate(pred_polys)]
        pred2gt_indices = [gt2pred_indices.index(pred_ind) if pred_ind in gt2pred_indices else -1 for pred_ind, _ in enumerate(pred_polys)]

        # 5. 计算指标

        room_metric = get_room_metric()
        print("room_metric:", room_metric)

        if len(pred_polys) == 0:
            room_metric_prec = 0
        else:
            room_metric_prec = sum(room_metric) / float(len(pred_polys))
        
        # 防止除零
        if len(gt_polys) > 0:
            room_metric_rec = sum(room_metric) / float(len(gt_polys))
        else:
            room_metric_rec = 0

        # 计算 Corner Metric (使用 Float)
        corner_metric, corner_dis, corner_match_details = get_corner_metric()
        pred_corners_n = sum([poly.shape[0] for poly in pred_polys])
        gt_corners_n = sum([poly.shape[0] for poly in gt_polys])
        print("corner_metric:", corner_metric)
        print("pred_corners_n:", pred_corners_n, "gt_corners_n:", gt_corners_n)

        if pred_corners_n > 0:
            corner_metric_prec = sum(corner_metric) / float(pred_corners_n)
            corner_dis /= float(pred_corners_n)
            corner_dis = corner_dis / img_size[0]  # 转换回原始尺度
        else:
            corner_metric_prec = 0
        
        if gt_corners_n > 0:
            corner_metric_rec = sum(corner_metric) / float(gt_corners_n)
        else:
            corner_metric_rec = 0

        # 计算 Angle Metric (使用 Float)
        angles_metric = get_angle_metric()
        if pred_corners_n > 0:
            angles_metric_prec = sum(angles_metric) / float(pred_corners_n)
        else:
            angles_metric_prec = 0
            
        if gt_corners_n > 0:
            angles_metric_rec = sum(angles_metric) / float(gt_corners_n)
        else:
            angles_metric_rec = 0

        result_dict = {
            'room_iou': best_iou_global,
            'room_prec': room_metric_prec,
            'room_rec': room_metric_rec,
            'corner_prec': corner_metric_prec,
            'corner_rec': corner_metric_rec,
            'corner_dis': corner_dis,
            'angles_prec': angles_metric_prec,
            'angles_rec': angles_metric_rec,
        }

        # ---- 导出顶点匹配详情 JSON ----
        if match_output_path is not None:
            match_data = {
                "threshold": threshold_original,
                "scale": float(scale),
                "size": int(img_size[0]),
                "offset_x": float(offset_x) if offset_x is not None else None,
                "offset_y": float(offset_y) if offset_y is not None else None,
                "corner_metric_dis_pixels": float(corner_metric_dis),
                "corner_metric_thresh": float(corner_metric_thresh),
                "angle_metric_thresh": float(angle_metric_thresh),
                "num_gt_rooms": len(gt_polys),
                "num_pred_rooms": len(pred_polys),
                "gt2pred_indices": [int(i) for i in gt2pred_indices],
                "pred2gt_indices": [int(i) for i in pred2gt_indices],
                "iou_global": float(best_iou_global),
                "room_metrics": [bool(r) for r in room_metric],
                "corner_match_details": corner_match_details,
                "result_summary": {
                    "room_iou": float(best_iou_global),
                    "room_prec": float(room_metric_prec),
                    "room_rec": float(room_metric_rec),
                    "corner_prec": float(corner_metric_prec),
                    "corner_rec": float(corner_metric_rec),
                    "corner_dis": float(corner_dis),
                    "angles_prec": float(angles_metric_prec),
                    "angles_rec": float(angles_metric_rec),
                },
            }
            os.makedirs(os.path.dirname(os.path.abspath(match_output_path)), exist_ok=True)
            with open(match_output_path, 'w', encoding='utf-8') as jf:
                json.dump(match_data, jf, indent=2, ensure_ascii=False)
        
        return result_dict

