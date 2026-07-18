"""
可视化顶点匹配结果（真实世界坐标）

用法:
    python visualize_matches.py --json result.json --output match.png
    python visualize_matches.py --json result.json --layout separate --output room

颜色约定:
    GT  多边形：黑色实线
    Pred 多边形：灰色实线
    GT 顶点：均为黑色
    Pred 顶点：
        绿色 (●) — 匹配成功（距离 ≤ 阈值）
        红色 (●) — 位置偏移（距离 > 阈值）
        蓝色 (●) — 多余顶点（从未被任何 GT 瞄准）
"""

import json
import argparse
import os
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import Polygon as MplPolygon


# ===================== 坐标还原 =====================
def denormalize(point, scale, size, offset_x=0.0, offset_y=0.0):
    """将归一化像素坐标还原为真实世界坐标（米），加上归一化前减去的偏移量。"""
    return (point[0] / size * scale + offset_x, point[1] / size * scale + offset_y)


# ===================== 在单 Axes 上绘制所有房间 =====================
def draw_all_rooms(ax, rooms, scale, size, offset_x=0.0, offset_y=0.0, show_links=True):
    """将所有房间对的 GT 和 Pred 叠加绘制到同一个坐标系上。"""
    targeted_pred_map = {}
    pred_matched_map = {}

    for room in rooms:
        pidx = room["pred_index"]
        targeted_pred_map[pidx] = set(m["nearest_pred_idx"] for m in room["gt_to_pred_matches"])
        pred_matched_map[pidx] = room["pred_vertex_matched"]

    for room in rooms:
        gt_verts = np.array([denormalize(v, scale, size, offset_x, offset_y) for v in room["gt_vertices"]])
        pred_verts = np.array([denormalize(v, scale, size, offset_x, offset_y) for v in room["pred_vertices"]])
        pidx = room["pred_index"]
        targeted = targeted_pred_map.get(pidx, set())
        matched = pred_matched_map.get(pidx, [])

        # ---- GT 多边形：黑色实线 + 黑色顶点 ----
        if gt_verts.size > 0:
            gt_poly = MplPolygon(gt_verts, closed=True, fill=False,
                                 edgecolor='black', linewidth=2.0, zorder=1)
            ax.add_patch(gt_poly)
            for v in gt_verts:
                ax.plot(v[0], v[1], 'o', color='black', markersize=7,
                        markerfacecolor='none', markeredgewidth=2, zorder=4)

        # ---- Pred 多边形：灰色实线 ----
        if pred_verts.size > 0:
            pred_poly = MplPolygon(pred_verts, closed=True, fill=False,
                                   edgecolor='gray', linewidth=2.0, zorder=2)
            ax.add_patch(pred_poly)

        # ---- Pred 顶点：三色 ----
        for i, v in enumerate(pred_verts):
            if matched[i]:
                ax.plot(v[0], v[1], 'o', color='green', markersize=7,
                        markerfacecolor='green', markeredgewidth=1.5, zorder=4)
            elif i in targeted:
                ax.plot(v[0], v[1], 'o', color='red', markersize=7,
                        markerfacecolor='red', markeredgewidth=1.5, zorder=4)
            else:
                ax.plot(v[0], v[1], 'o', color='blue', markersize=7,
                        markerfacecolor='blue', markeredgewidth=1.5, zorder=4)

        # ---- GT→Pred 连线 ----
        if show_links:
            for m in room["gt_to_pred_matches"]:
                gt_v = denormalize(m["gt_vertex"], scale, size, offset_x, offset_y)
                pred_v = denormalize(m["nearest_pred_vertex"], scale, size, offset_x, offset_y)
                matched = m.get("matched", False)
                line_color = '#00cc00' if matched else '#cccccc'
                line_width = 0.6 if matched else 0.3
                ax.plot([gt_v[0], pred_v[0]], [gt_v[1], pred_v[1]],
                        color=line_color, linewidth=line_width, linestyle=':',
                        alpha=0.7, zorder=0)

    ax.set_aspect('equal')
    ax.set_xlabel('X (meters)', fontsize=10)
    ax.set_ylabel('Y (meters)', fontsize=10)


# ===================== 图例 =====================
def add_legend(fig):
    """在图右侧添加统一图例。"""
    legend_elements = [
        mpatches.Patch(edgecolor='black', facecolor='none', linewidth=2, label='GT polygon'),
        mpatches.Patch(edgecolor='gray', facecolor='none', linewidth=2, label='Pred polygon'),
        plt.Line2D([0], [0], marker='o', color='w', markerfacecolor='green',
                   markersize=10, label='Pred: matched (≤threshold)'),
        plt.Line2D([0], [0], marker='o', color='w', markerfacecolor='red',
                   markersize=10, label='Pred: offset (>threshold)'),
        plt.Line2D([0], [0], marker='o', color='w', markerfacecolor='blue',
                   markersize=10, label='Pred: extra (no GT target)'),
    ]
    fig.legend(handles=legend_elements, loc='upper right', fontsize=9,
               framealpha=0.9, bbox_to_anchor=(0.98, 0.98))


# ===================== 主入口 =====================
def main():
    # # 所有房间一张叠加图
    # python visualize_matches.py --json result.json --output match.png

    # # 单独模式（每个房间一张图）
    # python visualize_matches.py --json result.json --layout separate --output room

    parser = argparse.ArgumentParser(description="可视化顶点匹配 JSON 结果")
    parser.add_argument("--json", type=str, required=True,
                        help="评估导出的 JSON 文件路径")
    parser.add_argument("--output", type=str, default=None,
                        help="输出图片路径（combined 模式单文件，separate 模式前缀）")
    parser.add_argument("--layout", type=str, choices=["combined", "separate"],
                        default="combined",
                        help="combined=所有房间叠加到一张图；separate=每房间单独一张图")
    parser.add_argument("--no-links", action="store_true",
                        help="不绘制 GT→Pred 的虚线连线")
    parser.add_argument("--only-invalid", action="store_true",
                        help="只绘制 room_valid=False 的房间（调试用）")
    args = parser.parse_args()

    with open(args.json, 'r', encoding='utf-8') as f:
        data = json.load(f)

    scale = data["scale"]
    size = data["size"]
    threshold = data["threshold"]
    rooms = data["corner_match_details"]
    offset_x = data.get("offset_x")
    offset_y = data.get("offset_y")
    if offset_x is None:
        offset_x = 0.0
    if offset_y is None:
        offset_y = 0.0

    if args.only_invalid:
        rooms = [r for r in rooms if not r.get("room_valid", False)]
    else:
        rooms = [r for r in rooms if r.get("gt_vertices")]

    if not rooms:
        print("No rooms to visualize.")
        return

    show_links = not args.no_links
    print(f"Visualizing {len(rooms)} room pairs (threshold={threshold}m, scale={scale:.3f}, size={size})")

    # ---- combined：所有房间叠加到一张图 ----
    if args.layout == "combined":
        fig, ax = plt.subplots(figsize=(10, 10))
        draw_all_rooms(ax, rooms, scale, size, offset_x=offset_x, offset_y=offset_y, show_links=show_links)

        fig.suptitle(
            f"Vertex Match Visualization  —  threshold={threshold} m  |  "
            f"scale={scale:.3f}  |  pixel_size={size}",
            fontsize=13, fontweight='bold', y=0.98
        )
        add_legend(fig)
        plt.tight_layout(rect=[0, 0, 0.95, 0.96])

        if args.output:
            out_path = args.output
            os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
            fig.savefig(out_path, dpi=200, bbox_inches='tight')
            print(f"Saved: {out_path}")
            plt.show()
        else:
            plt.show()

    # ---- separate：每房间单独一张图 ----
    else:
        for i, room in enumerate(rooms):
            fig, ax = plt.subplots(figsize=(8, 8))
            draw_all_rooms(ax, [room], scale, size, offset_x=offset_x, offset_y=offset_y, show_links=show_links)
            ax.set_title(
                f"GT#{room.get('gt_index', '?')}  ↔  Pred#{room.get('pred_index', '?')}  "
                f"(valid={room.get('room_valid', False)})",
                fontsize=12, fontweight='bold'
            )
            add_legend(fig)
            plt.tight_layout()

            if args.output:
                base, ext = os.path.splitext(args.output)
                out_path = f"{base}_room{i:02d}{ext or '.png'}"
                os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
                fig.savefig(out_path, dpi=200, bbox_inches='tight')
                print(f"Saved: {out_path}")
            else:
                plt.show()


if __name__ == "__main__":
    main()
