import subprocess
import logging
from pathlib import Path
from PreProcess.merge_json import merge_coco

LOG_FILE = Path("./preprocess.log")  # 日志文件路径
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)  # 自动创建 logs 文件夹

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S',
    handlers=[
        logging.StreamHandler(),                     # 控制台输出
        logging.FileHandler(LOG_FILE, mode='w', encoding='utf-8')  # 写入文件
    ]
)

def run_preprocess(exe, las, json, out, img_size):
    try:
        subprocess.run([exe, las, json, out, str(img_size)], check=True)
        logging.info(f"[subprocess]完成: {Path(las).name}")
    except subprocess.CalledProcessError as e:
        logging.error(f"[subprocess]失败: {las} - {e}")

def main():
    # 路径配置
    LAS_DIR = Path("./data/las")
    JSON_DIR = Path("./data/json")
    OUTPUT_DIR = Path("./data_512")
    EXECUTABLE = Path("./bin/PreProcess_size.exe")
    IMG_SIZE = 512

    # 批量处理
    for las in LAS_DIR.glob("*.las"):
        json = JSON_DIR / f"{las.stem}_floorplan.json"
        if not json.exists():
            logging.warning(f"跳过 {las.name}：缺少 {json.name}")
            continue
        run_preprocess(str(EXECUTABLE), str(las), str(json), str(OUTPUT_DIR) + "/", IMG_SIZE)

    # 合并 COCO
    merge_coco(json_dir=str(OUTPUT_DIR / "GT"), output_file=str(OUTPUT_DIR / "merged_coco.json"))
    logging.info("已合并 COCO 标注")

if __name__ == "__main__":
    main()