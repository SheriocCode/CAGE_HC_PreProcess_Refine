import json
import os
from pathlib import Path

def get_all_json_files(root_dir):
    json_files = []
    for root, dirs, files in os.walk(root_dir):
        for file in files:
            if file.endswith(".json"):
                json_files.append(os.path.join(root, file))
    return json_files

def convert_types(data):
    if isinstance(data, dict):
        for key, value in data.items():
            if key == "file_name":
                continue  # Skip filename (keep as str)
            elif key in ["segmentation", "area", "bbox"]:
                data[key] = convert_to_float(value)
            else:
                data[key] = convert_to_int(value)

        return data
    elif isinstance(data, list):
        return [convert_types(item) for item in data]
    else:
        return data

def convert_to_int(value):
    if isinstance(value, str) and value.replace("-", "").isdigit():
        return int(value)
    elif isinstance(value, (int, float)):
        return int(value)
    else:
        return value

def convert_to_float(value):
    if isinstance(value, list):
        return [convert_to_float(item) for item in value]
    elif isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return value
    elif isinstance(value, (int, float)):
        return float(value)
    else:
        return value

def merge_json_files(file_paths, output_file):
    merged_images = []
    merged_annotations = []
    image_id_offset = 0
    annotation_id_offset = 0
    id = 0
    image_id = 0
    diff_patt = "diff.txt"

    for file_path in file_paths:
        with open(file_path, 'r') as f:
            data = json.load(f)
            # data = convert_types(data)
            if (Path(file_path).stem != data['images'][0]['file_name'].split('.')[0]):
                print(f"Warning: Filename in {file_path} does not match the expected format.")
                with open(diff_patt, 'a') as diff_file:
                    diff_file.write(f"{file_path}\n")
                continue
            # Update image IDs and add to merged_images
            for image in data['images']:
                # image['id'] = (int)(image['id'])
                image['id'] = image_id
                image['width'] = (int)(image['width'])
                image['height'] = (int)(image['height'])
                merged_images.append(image)
            
            # Update annotation IDs and image IDs in annotations, then add to merged_annotations
            for annotation in data['annotations']:
                # print(annotation)
                for i in range(len(annotation['segmentation'])):
                    for j in range(len(annotation['segmentation'][i])):
                        annotation['segmentation'][i][j] = float(annotation['segmentation'][i][j])
                annotation['area'] = (float)(annotation['area'])
                annotation['iscrowd'] = (int)(annotation['iscrowd'])
                # annotation['image_id'] = (int)(annotation['image_id'])
                annotation['image_id'] = image_id
                for i in range(len(annotation['bbox'])):
                    annotation['bbox'][i] = float(annotation['bbox'][i])
                annotation['category_id'] = (int)(annotation['category_id'])
                annotation['id'] = id
                id = id + 1
                merged_annotations.append(annotation)
        image_id += 1

    # Create the merged JSON data
    merged_data = {
        "images": merged_images,
        "annotations": merged_annotations
    }

    # Write the merged data to the output file
    # with open(output_file, 'w') as f:
    #     json.dump(merged_data, f)

    return merged_data

def process_segmentation(json_data, file_path = ""):
    annos = json_data['annotations']
    for i in range(len(annos)):
        segmentation = annos[i]['segmentation']
        if len(segmentation[0]) > 0:
            x1, y1 = segmentation[0][0], segmentation[0][1]
            x2, y2 = segmentation[0][-2], segmentation[0][-1]
            if x1 == x2 and y1 == y2:
                annos[i]['segmentation'][0] = segmentation[0][:-2]  # 去掉最后一个角点
        if annos[i]['category_id'] >= 7:
            if (len(segmentation[0]) == 8):
                min_x = min(segmentation[0][0], segmentation[0][2], segmentation[0][4], segmentation[0][6])
                min_y = min(segmentation[0][1], segmentation[0][3], segmentation[0][5], segmentation[0][7])
                max_x = max(segmentation[0][0], segmentation[0][2], segmentation[0][4], segmentation[0][6])
                max_y = max(segmentation[0][1], segmentation[0][3], segmentation[0][5], segmentation[0][7])
                if (max_x - min_x) > (max_y - min_y):
                    annos[i]['segmentation'][0] = [min_x, (min_y + max_y) / 2, max_x, (min_y + max_y) / 2]
                else:
                    annos[i]['segmentation'][0] = [(min_x + max_x) / 2, min_y, (min_x + max_x) / 2, max_y]
    json_data['annotations'] = annos
    #保存处理后的json数据
    with open(file_path, 'w') as f:
        json.dump(json_data, f)

# Example usage
def merge_coco(json_dir, output_file):

    json_dir = json_dir
    json_files = get_all_json_files(json_dir)
    # Merge the files
    merged_data = merge_json_files(json_files, output_file)
    process_segmentation(merged_data, output_file)