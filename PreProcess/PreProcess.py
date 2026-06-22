import subprocess
import argparse  
# 命令行输入参数，包括lasfile,jsonfile,outputdir,可执行文件路径
# 调用PreProcess.exe，并将输入参数传递给PreProcess.exe

def generate_density_and_coco():
    parser = argparse.ArgumentParser(description='PreProcess for point cloud data')
    parser.add_argument('--lasfile', type=str, required=True, help='Path to the input LAS file')
    parser.add_argument('--jsonfile', type=str, required=True, help='Path to the input JSON file')
    parser.add_argument('--outputdir', type=str, required=True, help='Path to the output directory')
    parser.add_argument('--executable', type=str, required=True, help='Path to the PreProcess executable')
    parser.add_argument('--img_size', type=int, default=256, help='Size of the output images (default: 256)')

    args = parser.parse_args()

    # 构建命令行参数列表
    command = [
        args.executable,
        args.lasfile,
        args.jsonfile,
        args.outputdir,
        str(args.img_size)
    ]

    # 调用PreProcess.exe
    try:
        subprocess.run(command, check=True)
        print("PreProcess completed successfully.")
    except subprocess.CalledProcessError as e:
        print(f"An error occurred while running PreProcess: {e}")