"""
计算wall.las中每个点到gt.obj多边形边的最近距离，并根据距离着色。
"""
import numpy as np
import laspy
from pathlib import Path



# ===================== 1. 解析 gt.obj 提取多边形 =====================
def parse_obj(filepath):
    """解析OBJ文件，返回顶点列表和多边形列表"""
    vertices = []
    faces = []
    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split()
            if parts[0] == 'v':
                # v x y z
                vertices.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif parts[0] == 'f':
                # f v1 v2 v3 ... (1-based indices)
                face = [int(p) - 1 for p in parts[1:]]
                faces.append(face)
    return np.array(vertices), faces


def extract_edges(vertices, faces):
    """从多边形面提取所有边（线段）"""
    edges = []
    for face in faces:
        n = len(face)
        for i in range(n):
            v1 = vertices[face[i]]
            v2 = vertices[face[(i + 1) % n]]
            edges.append((v1[:2], v2[:2]))  # 只取 (x, y)
    return edges


# ===================== 2. 计算点到线段的最短距离 =====================
def point_to_segment_dist_sq(px, py, a1, a2):
    """
    计算点(px, py)到线段 a1->a2 的最近距离（平方）。
    向量化实现：px, py可批量，a1, a2为单个线段的两个端点。
    返回: dist^2 (标量或数组)
    """
    ax1, ay1 = a1
    ax2, ay2 = a2

    dx = ax2 - ax1
    dy = ay2 - ay1
    len_sq = dx * dx + dy * dy

    if len_sq < 1e-20:
        # 线段退化为点
        return (px - ax1) ** 2 + (py - ay1) ** 2

    # 投影参数 t，限制在[0,1]
    t = ((px - ax1) * dx + (py - ay1) * dy) / len_sq
    t = np.clip(t, 0.0, 1.0)

    # 投影点
    proj_x = ax1 + t * dx
    proj_y = ay1 + t * dy

    return (px - proj_x) ** 2 + (py - proj_y) ** 2


def main():
    # 分别指定 OBJ 和 LAS 的绝对路径
    OBJ_PATH = Path(r"E:\Desktop\Project\HC\CAGE_PreProcess_and_Refine\CAGE_results\2026-07-07-17-54-42_HC_all_512_data_rotate_flip_original_loss_raster_256_mixture_test\real_floorplans\dangdaiyungu_res_ff_RS10_7_real_floorplan.obj")
    LAS_PATH = Path(r"E:\Desktop\Project\HC\CAGE_PreProcess_and_Refine\CAGE_results\gt_wall\refine\dangdaiyungu_res_ff_RS10_7\res\wall.las")

    print(f"\n读取 OBJ: {OBJ_PATH}")
    vertices, faces = parse_obj(OBJ_PATH)
    print(f"  顶点数: {len(vertices)},  多边形数: {len(faces)}")
    for i, face in enumerate(faces):
        print(f"  多边形 {i+1}: {len(face)} 个顶点")

    edges = extract_edges(vertices, faces)
    print(f"  总边数: {len(edges)}")

    print(f"\n读取 LAS: {LAS_PATH}")
    las = laspy.read(LAS_PATH)
    total = len(las.points)
    print(f"  点数: {total}")

    # 提取 (x, y) 坐标
    x = las.x
    y = las.y
    z = las.z

    # 初始化距离数组
    min_dist = np.full(total, np.inf, dtype=np.float64)

    # 逐个边计算距离
    batch_size = 100000  # 分批处理以节省内存
    for edge_idx, (a1, a2) in enumerate(edges):
        print(f"  处理边 {edge_idx + 1}/{len(edges)}  [{a1[0]:.2f},{a1[1]:.2f}] -> [{a2[0]:.2f},{a2[1]:.2f}]")
        for start in range(0, total, batch_size):
            end = min(start + batch_size, total)
            dist_sq = point_to_segment_dist_sq(x[start:end], y[start:end], a1, a2)
            np.minimum(min_dist[start:end], dist_sq, out=min_dist[start:end])

    # 开方得到距离 (米)
    min_dist = np.sqrt(min_dist)

    # 统计距离分布
    print("\n=== 距离统计 ===")
    print(f"  最小距离: {min_dist.min():.4f} m ({min_dist.min()*100:.2f} cm)")
    print(f"  最大距离: {min_dist.max():.4f} m ({min_dist.max()*100:.2f} cm)")
    print(f"  平均距离: {min_dist.mean():.4f} m ({min_dist.mean()*100:.2f} cm)")

    categories = {
        "<2cm (绿色)": (0, 0.02),
        "2-5cm (草绿色)": (0.02, 0.05),
        "5-10cm (黄色)": (0.05, 0.10),
        ">10cm (浅灰)": (0.10, float('inf')),
    }
    for label, (lo, hi) in categories.items():
        count = np.sum((min_dist >= lo) & (min_dist < hi))
        print(f"  {label}: {count} 点 ({100*count/total:.1f}%)")

    # 着色
    print("\n着色中...")
    new_red = np.zeros(total, dtype=np.uint8)
    new_green = np.zeros(total, dtype=np.uint8)
    new_blue = np.zeros(total, dtype=np.uint8)

    for lo, hi, cr, cg, cb in [
        (0,      0.02,  6,   131, 6  ),   # 绿色
        (0.02,   0.05,  144, 237, 144),   # 草绿色
        (0.05,   0.10,  255, 255, 0  ),   # 黄色
        (0.10,   float('inf'), 220, 220, 220), # 浅灰
    ]:
        mask = (min_dist >= lo) & (min_dist < hi)
        new_red[mask] = cr
        new_green[mask] = cg
        new_blue[mask] = cb

    las.red = new_red
    las.green = new_green
    las.blue = new_blue

    # 写入新文件
    out_path = OBJ_PATH.parent / f'colored_{OBJ_PATH.stem}.las'
    print(f"\n写入 {out_path}...")
    las.write(out_path)
    print("完成！")


if __name__ == "__main__":
    main()
