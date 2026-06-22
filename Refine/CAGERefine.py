# python=3.8
import subprocess
import argparse

class CAGERefine:
    def __init__(self, executable_path):
        self.executable_path = executable_path

    def run(self, input_file, output_file, mesh_file, min_wall_len, twice_matching, wall_cut, wall_id, surface_grow_threshold, min_wall_points):
        # 构造命令行参数，顺序和C++代码中的参数顺序一致
        command = [
            self.executable_path,
            input_file,
            output_file,
            mesh_file,
            str(wall_id),
            str(min_wall_len),
            str(int(twice_matching)),  # 转换布尔值为 0 或 1
            str(int(wall_cut)),        # 转换布尔值为 0 或 1
            str(min_wall_points),
            str(surface_grow_threshold)
        ]

        print("Running command:", " ".join(command))

        try:
            # 调用可执行文件
            result = subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            print("CAGERefine completed successfully.")
            # print("Output:", result.stdout.decode())
        except subprocess.CalledProcessError as e:
            print("CAGERefine failed")
            raise RuntimeError("CAGERefine execution failed.")

if __name__ == "__main__":
    # 使用 argparse 解析命令行参数
    parser = argparse.ArgumentParser(description="Run CAGERefine with dynamic input and output.")
    parser.add_argument("-i", "--input", required=True, help="Input file name")
    parser.add_argument("-o", "--output", required=True, help="Output file name")
    parser.add_argument("--mesh_path", required=True, help="Mesh path")
    parser.add_argument("--min_wall_len", type=float, default=0.2, help="Minimum wall length (default: 0.2)")
    parser.add_argument("--twice_matching", action="store_true", help="Enable twice matching")
    parser.add_argument("--wall_cut", action="store_true", help="Enable wall cut")
    parser.add_argument("--executable_path",  help="Path to CAGERefine executable")
    parser.add_argument("--min_wall_points", type=int, default=100, help="Minimum wall points (default: 100)")
    parser.add_argument("--wall_id", type=int, default=1, help="Wall ID (default: 1)")
    parser.add_argument("--surface_grow_threshold", type=float, default=0.05, help="Surface grow threshold (default: 0.05)")
    args = parser.parse_args()

    # 可执行文件路径
    executable_path = args.executable_path

    # 调用 CAGERefine
    cage_refine = CAGERefine(executable_path)
    cage_refine.run(
        input_file=args.input,
        output_file=args.output,
        mesh_file=args.mesh_path,
        min_wall_len=args.min_wall_len,
        twice_matching=args.twice_matching,
        wall_cut=args.wall_cut,
        wall_id=args.wall_id,
        surface_grow_threshold=args.surface_grow_threshold,
        min_wall_points=args.min_wall_points
    )

    