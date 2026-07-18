"""
将评估 JSON 导出为 DXF 格式，供 CloudCompare / AutoCAD 查看。

用法:
    python eval/export_dxf.py --json eval/result.json --output eval/result.dxf

DXF 图层结构:
    GT          - GT 多边形边（黑色 LWPOLYLINE）
    GT_VERTICES - GT 顶点（黑色 POINT）
    PRED_EDGES  - Pred 多边形边（灰色 LWPOLYLINE）
    PRED_MATCHED    - 匹配成功顶点（绿色 POINT）
    PRED_OFFSET     - 位置偏移顶点（红色 POINT）
    PRED_EXTRA      - 多余顶点（蓝色 POINT）
    LINKS_MATCHED   - GT→Pred 匹配连线（绿色 LINE）
    LINKS_OFFSET    - GT→Pred 超限连线（灰色 LINE）
"""

import json
import argparse
import os
import numpy as np
import ezdxf
from ezdxf import colors


# ===================== 坐标转换 =====================
def denormalize(point, scale, size, offset_x=0.0, offset_y=0.0):
    """将归一化像素坐标还原为真实世界坐标（米），加上归一化前减去的偏移量。"""
    return (point[0] / size * scale + offset_x, point[1] / size * scale + offset_y)


# ===================== DXF 颜色 =====================
# 同时写入 ACI + true color。CloudCompare 对部分 ACI 灰度索引的解释不稳定，
# true color 可以避免“黑点被显示成白/亮灰”的查看器差异。
COLOR_BLACK = {"aci": 250, "rgb": (20, 20, 20)}
COLOR_RED   = {"aci": 1, "rgb": (255, 0, 0)}
COLOR_GREEN = {"aci": 3, "rgb": (0, 255, 0)}
COLOR_BLUE  = {"aci": 5, "rgb": (0, 0, 255)}
COLOR_GRAY  = {"aci": 8, "rgb": (130, 130, 130)}

# ===================== 图层名 =====================
LAYER_GT            = "GT"
LAYER_GT_VERTS      = "GT_VERTICES"
LAYER_PRED_EDGES    = "PRED_EDGES"
LAYER_PRED_MATCHED  = "PRED_MATCHED"
LAYER_PRED_OFFSET   = "PRED_OFFSET"
LAYER_PRED_EXTRA    = "PRED_EXTRA"
LAYER_LINKS_MATCHED = "LINKS_MATCHED"
LAYER_LINKS_OFFSET  = "LINKS_OFFSET"


def make_doc(layer_defs):
    """创建 AutoCAD 兼容的 DXF 文档并注册图层。"""
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = 6  # meters

    for name, color in layer_defs:
        if name in doc.layers:
            layer = doc.layers.get(name)
        else:
            layer = doc.layers.new(name)
        layer.dxf.color = color["aci"]
        layer.dxf.true_color = colors.rgb2int(color["rgb"])

    return doc


def entity_attribs(layer, color):
    return {
        "layer": layer,
        "color": color["aci"],
        "true_color": colors.rgb2int(color["rgb"]),
    }


def add_vertex_marker(msp, x, y, layer, color):
    """用 DXF POINT 标记顶点。"""
    msp.add_point(
        (x, y, 0.0),
        dxfattribs=entity_attribs(layer, color),
    )


# ===================== 核心导出 =====================
def export_dxf(json_path, output_path):
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    scale = data["scale"]
    size = data["size"]
    offset_x = data.get("offset_x")
    offset_y = data.get("offset_y")
    if offset_x is None:
        offset_x = 0.0
    if offset_y is None:
        offset_y = 0.0
    rooms = data["corner_match_details"]

    layer_defs = [
        (LAYER_GT, COLOR_BLACK),
        (LAYER_GT_VERTS, COLOR_BLACK),
        (LAYER_PRED_EDGES, COLOR_GRAY),
        (LAYER_PRED_MATCHED, COLOR_GREEN),
        (LAYER_PRED_OFFSET, COLOR_RED),
        (LAYER_PRED_EXTRA, COLOR_BLUE),
        (LAYER_LINKS_MATCHED, COLOR_GREEN),
        (LAYER_LINKS_OFFSET, COLOR_GRAY),
    ]
    doc = make_doc(layer_defs)
    msp = doc.modelspace()
    entity_count = 0

    for room in rooms:
        if not room.get("gt_vertices"):
            continue

        gt_verts_norm = np.array(room["gt_vertices"])
        pred_verts_norm = np.array(room["pred_vertices"])

        gt_verts = [denormalize(v, scale, size, offset_x, offset_y) for v in gt_verts_norm]
        pred_verts = [denormalize(v, scale, size, offset_x, offset_y) for v in pred_verts_norm]

        # 收集被瞄准的 pred 顶点索引
        targeted = set()
        for m in room["gt_to_pred_matches"]:
            targeted.add(m["nearest_pred_idx"])

        pred_matched = room.get("pred_vertex_matched", [False] * len(pred_verts))

        # ---- GT 多边形边（黑） + 顶点（黑） ----
        if len(gt_verts) >= 2:
            msp.add_lwpolyline(
                gt_verts,
                close=True,
                dxfattribs=entity_attribs(LAYER_GT, COLOR_BLACK),
            )
            entity_count += 1
        for v in gt_verts:
            add_vertex_marker(msp, v[0], v[1], LAYER_GT_VERTS, COLOR_BLACK)
            entity_count += 1

        # ---- Pred 多边形边（灰） ----
        if len(pred_verts) >= 2:
            msp.add_lwpolyline(
                pred_verts,
                close=True,
                dxfattribs=entity_attribs(LAYER_PRED_EDGES, COLOR_GRAY),
            )
            entity_count += 1

        # ---- Pred 顶点（三色） ----
        for i, v in enumerate(pred_verts):
            if pred_matched[i]:
                layer, color = LAYER_PRED_MATCHED, COLOR_GREEN
            elif i in targeted:
                layer, color = LAYER_PRED_OFFSET, COLOR_RED
            else:
                layer, color = LAYER_PRED_EXTRA, COLOR_BLUE
            add_vertex_marker(msp, v[0], v[1], layer, color)
            entity_count += 1

        # ---- GT→Pred 连线 ----
        for m in room["gt_to_pred_matches"]:
            gt_v = denormalize(m["gt_vertex"], scale, size, offset_x, offset_y)
            pred_v = denormalize(m["nearest_pred_vertex"], scale, size, offset_x, offset_y)
            if m.get("matched", False):
                layer, color = LAYER_LINKS_MATCHED, COLOR_GREEN
            else:
                layer, color = LAYER_LINKS_OFFSET, COLOR_GRAY
            msp.add_line(
                (gt_v[0], gt_v[1], 0.0),
                (pred_v[0], pred_v[1], 0.0),
                dxfattribs=entity_attribs(layer, color),
            )
            entity_count += 1

    doc.saveas(output_path)
    print(f"Wrote {entity_count} DXF entities -> {output_path}")


# ===================== CLI =====================
def main():
    # python export_dxf.py --json result.json [--output output.dxf]
    parser = argparse.ArgumentParser(description="将评估 JSON 导出为 DXF")
    parser.add_argument("--json", type=str, required=True)
    parser.add_argument("--output", type=str, default=None)
    args = parser.parse_args()

    if args.output is None:
        base = os.path.splitext(args.json)[0]
        args.output = base + ".dxf"

    export_dxf(args.json, args.output)
    print(f"Done -> {args.output}")


if __name__ == "__main__":
    main()
