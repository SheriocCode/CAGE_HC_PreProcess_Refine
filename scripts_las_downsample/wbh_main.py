# -*- coding: utf-8 -*-
import os
import sys
import subprocess
import shutil

# ===================== Windows控制台中文乱码修复（保留）=====================
os.system('chcp 65001 > nul 2>&1')
if sys.platform == 'win32':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass
else:
    sys.stdout.encoding = 'utf-8'

# ===================== 【核心配置区】请根据你的实际情况修改 =====================
# 1. CloudCompare的可执行文件路径（ccCommandLine.exe/CloudCompare.exe，核对实际安装路径！）
CC_PATH = "E:\CloudCompare\CloudCompare.exe"
# 2. 你的点云根目录（和之前一致，无需多改）
ROOT_DIRECTORY = "I:/CHCNAV-indoor3d-v2.0"
# 3. 抽稀比例：0-100的整数，代表保留点云的百分比（如50=保留50%，20=保留20%，按需调整）
DOWNSAMPLE_RATIO = 50
# 4. 抽稀后统一输出的文件夹名（会自动创建在根目录下）
OUTPUT_FOLDER_NAME = "D:\wbh\RS\RS-downsample1"
# ==============================================================================
TEST_NAMES = []

def read_house_names(file_path):
    """
    通用读取房屋名TXT文件，兼容两种格式，自动过滤无效行并去重
    :param file_path: TXT文件的绝对路径/相对路径（如r"I:/test/names1.txt"）
    :return: 去重后的房屋名列表（按读取顺序保留，无重复）
    """
    house_names = []
    try:
        # 以UTF-8编码打开文件，兼容中文，newline=''统一换行符
        with open(file_path, 'r', encoding='utf-8', newline='') as f:
            for line_num, line in enumerate(f, start=1):
                # 步骤1：去除行首尾的空白字符（空格、换行、制表符、全角空格等）
                clean_line = line.strip()
                # 步骤2：过滤无效行——空行 / 含冒号的标识行（如RS10_001：、S20：）
                if not clean_line or '：' in clean_line or ':' in clean_line:
                    continue
                # 步骤3：收集有效房屋名
                house_names.append(clean_line)
        
        # 步骤4：去重（保持读取顺序，Python3.7+字典有序特性）
        house_names = list(dict.fromkeys(house_names))
        print(f"【读取成功】{file_path} → 提取有效房屋名{len(house_names)}个（已去重）")
        return house_names
    
    except FileNotFoundError:
        print(f"【读取失败】文件不存在：{file_path}")
        return []
    except PermissionError:
        print(f"【读取失败】权限不足，无法读取：{file_path}")
        return []
    except Exception as e:
        print(f"【读取失败】文件{file_path}读取出错：{str(e)}")
        return []

def batch_downsample_las_with_cc():
    """
    调用CloudCompare命令行批量抽稀LAS点云：
    1. 遍历：根目录→二级目录→房屋文件夹
    2. 优先级：优先处理LAS_Refined文件夹，无则处理LAS文件夹
    3. 抽稀：调用CC随机抽稀，按配置比例保留点云
    4. 输出：所有抽稀后的文件按原文件名统一存入根目录的OUTPUT_FOLDER_NAME文件夹
    """
    # 1. 定义关键路径
    # 统一输出文件夹的绝对路径（根目录下）
    output_dir = os.path.join(ROOT_DIRECTORY, OUTPUT_FOLDER_NAME)
    # 校验CloudCompare可执行文件是否存在
    if not os.path.isfile(CC_PATH):
        print(f"【致命错误】CloudCompare路径不存在：{CC_PATH}")
        print(f"请核对CC安装路径，新版CC一般是CloudCompare.exe，旧版是bin/ccCommandLine.exe")
        return
    # 校验根目录是否存在
    if not os.path.isdir(ROOT_DIRECTORY):
        print(f"【致命错误】点云根目录不存在：{ROOT_DIRECTORY}")
        return
    # 自动创建输出文件夹（不存在则创建，存在则跳过）
    os.makedirs(output_dir, exist_ok=True)
    print(f"【初始化完成】抽稀后文件统一输出到：{output_dir}")
    print(f"【抽稀配置】保留点云百分比：{DOWNSAMPLE_RATIO}%")
    print(f"【CC路径】：{CC_PATH}\n")

    # 2. 遍历根目录下的所有二级目录
    for second_level_name in os.listdir(ROOT_DIRECTORY):
        second_level_path = os.path.join(ROOT_DIRECTORY, second_level_name)
        if not os.path.isdir(second_level_path):
            print(f"【跳过】非二级目录：{second_level_path}")
            continue

        # 3. 遍历二级目录下的所有房屋文件夹
        for house_name in os.listdir(second_level_path):
            house_path = os.path.join(second_level_path, house_name)
            if not os.path.isdir(house_path):
                print(f"【跳过】非房屋名称文件夹：{house_path}")
                continue
            print(f"===== 开始处理房屋：{house_name} =====")

            # 4. 判断文件夹优先级：LAS_Refined > LAS
            las_refined_dir = os.path.join(house_path, "LAS_Refined")
            las_dir = os.path.join(house_path, "LAS")
            target_dir = None
            if os.path.isdir(las_refined_dir):
                target_dir = las_refined_dir
                print(f"【识别成功】存在LAS_Refined文件夹，处理该目录：{target_dir}")
            elif os.path.isdir(las_dir):
                target_dir = las_dir
                print(f"【识别成功】无LAS_Refined，处理LAS文件夹：{target_dir}")
            else:
                print(f"【警告】房屋{house_name}下无LAS_Refined和LAS文件夹，跳过\n")
                continue

            # 5. 筛选目标文件夹下的LAS点云文件（兼容.las/.LAS，仅处理文件）
            las_files = []
            for file_name in os.listdir(target_dir):
                file_path = os.path.join(target_dir, file_name)
                # 仅处理文件，且后缀为las（不区分大小写）
                if os.path.isfile(file_path) and os.path.splitext(file_name)[1].lower() == ".las":
                    las_files.append((file_path, file_name))  # 保存（文件路径，原文件名）

            if not las_files:
                print(f"【警告】{target_dir}下无.las点云文件，跳过\n")
                continue

            # 6. 遍历每个LAS文件，调用CloudCompare抽稀
            for las_file_path, las_file_name in las_files:
                # 抽稀后的输出文件路径（统一文件夹+原文件名）
                if (house_name in TEST_NAMES):
                    output_file_path = os.path.join(output_dir, "Test", las_file_name)
                else:
                    output_file_path = os.path.join(output_dir, "Train", las_file_name)
                # 重名提示：若输出文件夹已存在同名文件，提醒覆盖风险
                if os.path.exists(output_file_path):
                    print(f"【重名警告】输出文件夹已存在{las_file_name}，抽稀后将覆盖该文件！")
                    continue

                # if las_file_name != house_name:
                #     continue

                try:
                    # 构造CloudCompare命令行参数【核心】
                    # 关键参数说明：
                    # -SILENT：静默运行，不弹出CloudCompare窗口
                    # -O：打开指定的点云文件
                    # -SUBSAMPLE X：随机抽稀，保留X%的点云（0-100）
                    # -EXPORT_CLOUDS：导出点云
                    # -SAVE_CLOUDS FILE "路径"：将抽稀后的点云保存到指定路径（原格式LAS）
                    cmd = [
                            CC_PATH, "-SILENT", "-AUTO_SAVE", "OFF",
                            "-O", str(las_file_path), 
                            "-SS", "SPATIAL", str(0.01),  # 空间抽稀核心（缩写版）
                            "-C_EXPORT_FMT", "LAS",          # 新增：指定导出格式为PLY
                            "-SAVE_CLOUDS", "FILE", str(output_file_path) 
                        ]
                    # 将参数拼接为完整命令行（Windows格式）
                    cc_cmd = " ".join(cmd)
                    # 执行命令行，捕获输出和返回码
                    # shell=True：Windows下执行命令行；encoding/errors：处理中文，避免乱码
                    result = subprocess.run(
                        cc_cmd,
                        shell=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        encoding='utf-8',
                        errors='ignore'
                    )

                    # 校验抽稀是否成功：返回码0=成功，非0=失败
                    if result.returncode == 0 and os.path.exists(output_file_path):
                        print(f"【抽稀成功】{las_file_name} → 输出至：{output_file_path}")
                    else:
                        # 打印CC的错误信息，方便排查
                        error_info = result.stderr if result.stderr else "无详细错误信息"
                        print(f"【抽稀失败】{las_file_name}，CC返回码：{result.returncode}，错误：{error_info[:200]}")

                except Exception as e:
                    # 捕获其他异常（如权限不足、文件被占用）
                    print(f"【执行异常】{las_file_name}，原因：{str(e)}")

            print(f"===== 房屋{house_name}处理完成 =====\n")

    print(f"\n【批量抽稀完成】所有抽稀后的点云均存储在：{output_dir}")
    print(f"提示：若需调整抽稀比例，修改代码中DOWNSAMPLE_RATIO参数即可（0-100）")

# 切换空间抽稀的备注：若需要按**空间间距抽稀**（而非百分比），将-SUBSAMPLE替换为-SPATIAL_SUBSAMPLE
# 示例：-SPATIAL_SUBSAMPLE 0.05 → 按0.05米的空间间距抽稀（单位：米，按需调整）
# 替换后的cc_commands中抽稀行：f"-SPATIAL_SUBSAMPLE 0.05"

def copy_json_files(root_dir, TEST_NAMES):
    """
    复制JSON文件到指定目录：
    1. 遍历：根目录→二级目录→房屋文件夹→Annotations
    2. 无Annotations则写入lack_GT.txt；有则筛选JSON文件
    3. 复制规则：房屋名在TEST_NAMES→root/test；不在→root/train
    4. 防覆盖：重名文件自动加序号（如house_001_1.json）
    :param root_dir: 根目录路径
    :param TEST_NAMES: 测试集房屋名列表（由read_house_names函数生成）
    """
    # 【新增】定义train/test文件夹路径，自动创建（不存在则创建）
    train_dir = "D:/wbh/RS/json/Train"
    test_dir = "D:/wbh/RS/json/Test"
    os.makedirs(train_dir, exist_ok=True)
    os.makedirs(test_dir, exist_ok=True)
    print(f"【初始化完成】train目录：{train_dir} | test目录：{test_dir}")

    # 定义lack_GT.txt路径（建议和root_dir关联，避免硬编码I:/）
    lack_gt_file = os.path.join(root_dir, "lack_GT.txt")

    # 遍历根目录下的二级目录
    for second_level_name in os.listdir(root_dir):
        second_level_path = os.path.join(root_dir, second_level_name)
        if not os.path.isdir(second_level_path):
            print("【跳过】非二级目录：{}".format(second_level_path))
            continue

        # 遍历二级目录下的房屋名称文件夹
        for house_name in os.listdir(second_level_path):
            house_path = os.path.join(second_level_path, house_name)
            if not os.path.isdir(house_path):
                print("【跳过】非房屋名称文件夹：{}".format(house_path))
                continue
            print("\n===== 开始处理房屋：{} =====".format(house_name))

            # 进入Annotations文件夹
            annotations_dir = os.path.join(house_path, "Annotations")
            target_dir = None
            if os.path.isdir(annotations_dir):
                target_dir = annotations_dir
                print("【识别成功】存在annotations文件夹，目标目录：{}".format(target_dir))
            else:
                # 无文件夹：将房屋名写入lack_GT.txt，一个房屋一行
                try:
                    # with open(lack_gt_file, "a", encoding="utf-8", newline='') as f:
                    #     f.write(house_name + "\n")
                    print("【记录缺失】无annotations文件夹，房屋名{}已写入{}".format(house_name, lack_gt_file))
                    continue
                except OSError as e:
                    print("【失败】写入lack_GT.txt出错：{}，原因：{}".format(lack_gt_file, str(e)))
                    continue

            # 筛选目标文件夹下的.json文件（兼容大小写）
            json_files = []
            for file_name in os.listdir(target_dir):
                file_path = os.path.join(target_dir, file_name)
                if os.path.isfile(file_path) and os.path.splitext(file_name)[1].lower() == ".json":
                    json_files.append((file_path, file_name))  # 保存（路径，文件名）

            if not json_files:
                print("【警告】{}下无.json文件，跳过".format(target_dir))
                continue

            # 【核心修改】判断房屋名所属目录（test/train）
            if house_name in TEST_NAMES:
                dest_base_dir = test_dir
                print(f"【目录匹配】房屋{house_name}在测试集，复制到test目录")
            else:
                dest_base_dir = train_dir
                print(f"【目录匹配】房屋{house_name}不在测试集，复制到train目录")

            # 处理每个json文件复制
            for old_file_path, old_file_name in json_files:
                # 构建目标复制路径（test/train + 原文件名）
                new_file_path = os.path.join(dest_base_dir, old_file_name)

                # 防覆盖：若目标路径已存在，自动加序号（如house_001_1.json）
                count = 1
                while os.path.exists(new_file_path):
                    new_file_name = "{}_{}.json".format(os.path.splitext(old_file_name)[0], count)
                    new_file_path = os.path.join(dest_base_dir, new_file_name)
                    count += 1

                # 执行文件复制，捕获异常
                try:
                    # copy2：保留文件元数据（创建时间、修改时间等），比shutil.copy更友好
                    shutil.copy2(old_file_path, new_file_path)
                    print("【成功复制】{} → {}".format(old_file_name, new_file_path))
                except FileNotFoundError:
                    print("【复制失败】源文件不存在：{}".format(old_file_path))
                except PermissionError:
                    print("【复制失败】权限不足，无法写入：{}".format(new_file_path))
                except OSError as e:
                    print("【复制失败】{} → {} 出错：{}".format(old_file_name, new_file_path, str(e)))

            print(f"===== 房屋{house_name}处理完成 =====\n")


if __name__ == "__main__":
    test_names1 = read_house_names("I:/CHCNAV-indoor3d-v2.0/ff_test_v2.0.txt")
    test_names2 = read_house_names("I:/CHCNAV-indoor3d-v2.0/uf_test_v2.0.txt")
    TEST_NAMES = test_names1 + test_names2

    root_dir = "I:/CHCNAV-indoor3d-v2.0"
    # copy_json_files(root_dir, TEST_NAMES)
    batch_downsample_las_with_cc()
