"""
将评估 JSON 导出为 DXF 格式，供 CloudCompare 查看。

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


# ===================== DXF 构建工具 =====================
class DxfWriter:
    """最小化 DXF 写入器，带 TABLES（LAYER 定义）+ ENTITIES 段。"""

    def __init__(self, path):
        self.f = open(path, 'w', encoding='utf-8')
        self.entity_count = 0
        self._layer_defs = []  # (name, color_index)

    def register_layer(self, name, color_index):
        """注册图层，确保 TABLES 段写出图层定义。"""
        self._layer_defs.append((name, color_index))

    def _write_tables(self):
        """写入 TABLES 段，显式定义每个图层的颜色。"""
        if not self._layer_defs:
            return
        self.f.write("0\nSECTION\n2\nTABLES\n")
        self.f.write("0\nTABLE\n2\nLAYER\n")
        self._write_group(70, len(self._layer_defs))
        for name, color in self._layer_defs:
            self.f.write("0\nLAYER\n")
            self._write_group(2, name)
            self._write_group(70, 0)
            self._write_group(62, color)
        self.f.write("0\nENDTAB\n0\nENDSEC\n")

    def _write_entities_header(self):
        self.f.write("0\nSECTION\n2\nENTITIES\n")

    def _write_footer(self):
        self.f.write("0\nENDSEC\n0\nEOF\n")

    def _write_group(self, code, value):
        self.f.write(f"{code}\n{value}\n")

    def add_lwpolyline(self, vertices, layer, color_index, closed=True):
        """写入闭合/非闭合 LWPOLYLINE。"""
        self.f.write("0\nLWPOLYLINE\n")
        self._write_group(8, layer)
        self._write_group(62, color_index)
        self._write_group(90, len(vertices))
        self._write_group(70, 1 if closed else 0)
        for x, y in vertices:
            self._write_group(10, f"{x:.6f}")
            self._write_group(20, f"{y:.6f}")
        self.entity_count += 1

    def add_point(self, x, y, layer, color_index):
        """写入点。"""
        self.f.write("0\nPOINT\n")
        self._write_group(8, layer)
        self._write_group(62, color_index)
        self._write_group(10, f"{x:.6f}")
        self._write_group(20, f"{y:.6f}")
        self._write_group(30, "0.0")
        self.entity_count += 1

    def add_line(self, x1, y1, x2, y2, layer, color_index):
        """写入线段。"""
        self.f.write("0\nLINE\n")
        self._write_group(8, layer)
        self._write_group(62, color_index)
        self._write_group(10, f"{x1:.6f}")
        self._write_group(20, f"{y1:.6f}")
        self._write_group(30, "0.0")
        self._write_group(11, f"{x2:.6f}")
        self._write_group(21, f"{y2:.6f}")
        self._write_group(31, "0.0")
        self.entity_count += 1

    def close(self):
        print(f"Wrote {self.entity_count} DXF entities → {self.f.name}")
        self.f.close()


# ===================== 坐标转换 =====================
def denormalize(point, scale, size, offset_x=0.0, offset_y=0.0):
    """将归一化像素坐标还原为真实世界坐标（米），加上归一化前减去的偏移量。"""
    return (point[0] / size * scale + offset_x, point[1] / size * scale + offset_y)


# ===================== DXF 颜色索引 =====================
COLOR_BLACK  = 250  # ACI 灰度 250，最接近黑
COLOR_RED    = 1
COLOR_GREEN  = 3
COLOR_BLUE   = 5
COLOR_GRAY   = 8

# ===================== 图层名 =====================
LAYER_GT            = "GT"
LAYER_GT_VERTS      = "GT_VERTICES"
LAYER_PRED_EDGES    = "PRED_EDGES"
LAYER_PRED_MATCHED  = "PRED_MATCHED"
LAYER_PRED_OFFSET   = "PRED_OFFSET"
LAYER_PRED_EXTRA    = "PRED_EXTRA"
LAYER_LINKS_MATCHED = "LINKS_MATCHED"
LAYER_LINKS_OFFSET  = "LINKS_OFFSET"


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

    dxf = DxfWriter(output_path)

    # 注册所有图层，确保 TABLES 段写入图层颜色定义
    dxf.register_layer(LAYER_GT, COLOR_BLACK)
    dxf.register_layer(LAYER_GT_VERTS, COLOR_BLACK)
    dxf.register_layer(LAYER_PRED_EDGES, COLOR_GRAY)
    dxf.register_layer(LAYER_PRED_MATCHED, COLOR_GREEN)
    dxf.register_layer(LAYER_PRED_OFFSET, COLOR_RED)
    dxf.register_layer(LAYER_PRED_EXTRA, COLOR_BLUE)
    dxf.register_layer(LAYER_LINKS_MATCHED, COLOR_GREEN)
    dxf.register_layer(LAYER_LINKS_OFFSET, COLOR_GRAY)

    dxf._write_tables()
    dxf._write_entities_header()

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
            dxf.add_lwpolyline(gt_verts, LAYER_GT, COLOR_BLACK, closed=True)
        for v in gt_verts:
            dxf.add_point(v[0], v[1], LAYER_GT_VERTS, COLOR_BLACK)

        # ---- Pred 多边形边（灰） ----
        if len(pred_verts) >= 2:
            dxf.add_lwpolyline(pred_verts, LAYER_PRED_EDGES, COLOR_GRAY, closed=True)

        # ---- Pred 顶点（三色） ----
        for i, v in enumerate(pred_verts):
            if pred_matched[i]:
                dxf.add_point(v[0], v[1], LAYER_PRED_MATCHED, COLOR_GREEN)
            elif i in targeted:
                dxf.add_point(v[0], v[1], LAYER_PRED_OFFSET, COLOR_RED)
            else:
                dxf.add_point(v[0], v[1], LAYER_PRED_EXTRA, COLOR_BLUE)

        # ---- GT→Pred 连线 ----
        for m in room["gt_to_pred_matches"]:
            gt_v = denormalize(m["gt_vertex"], scale, size, offset_x, offset_y)
            pred_v = denormalize(m["nearest_pred_vertex"], scale, size, offset_x, offset_y)
            if m.get("matched", False):
                dxf.add_line(gt_v[0], gt_v[1], pred_v[0], pred_v[1],
                             LAYER_LINKS_MATCHED, COLOR_GREEN)
            else:
                dxf.add_line(gt_v[0], gt_v[1], pred_v[0], pred_v[1],
                             LAYER_LINKS_OFFSET, COLOR_GRAY)

    dxf._write_footer()
    dxf.close()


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
    print(f"Done → {args.output}")


if __name__ == "__main__":
    main()
