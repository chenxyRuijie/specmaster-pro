#!/usr/bin/env python3
"""
CSV 文件分割工具 - 用于大文件传输
把大 CSV 切成小片，上传后可以合并
"""

import sys
import os

def split_csv(input_file, chunk_size_mb=5):
    """
    按大小分割 CSV 文件
    
    Args:
        input_file: 输入 CSV 文件路径
        chunk_size_mb: 每个分片大小（MB），默认 5MB
    """
    chunk_size_bytes = chunk_size_mb * 1024 * 1024
    
    if not os.path.exists(input_file):
        print(f"错误: 文件不存在 {input_file}")
        return
    
    file_size = os.path.getsize(input_file)
    print(f"原文件大小: {file_size / (1024*1024):.2f} MB")
    print(f"分片大小: {chunk_size_mb} MB")
    print(f"预计分片数: {file_size // chunk_size_bytes + 1}")
    print()
    
    base_name = os.path.splitext(input_file)[0]
    chunk_num = 0
    current_size = 0
    
    # 打开输入文件
    with open(input_file, 'r', encoding='utf-8', errors='ignore') as f:
        # 读取表头
        header = f.readline()
        
        # 创建第一个输出文件
        chunk_file = f"{base_name}_part{chunk_num:03d}.csv"
        out = open(chunk_file, 'w', encoding='utf-8')
        out.write(header)
        current_size = len(header.encode('utf-8'))
        
        print(f"创建: {chunk_file}")
        
        # 逐行读取并写入
        for line_num, line in enumerate(f, start=2):
            line_size = len(line.encode('utf-8'))
            
            # 如果当前分片已满，创建新分片
            if current_size + line_size > chunk_size_bytes and line_num > 2:
                out.close()
                chunk_num += 1
                chunk_file = f"{base_name}_part{chunk_num:03d}.csv"
                out = open(chunk_file, 'w', encoding='utf-8')
                out.write(header)
                current_size = len(header.encode('utf-8'))
                print(f"创建: {chunk_file}")
            
            out.write(line)
            current_size += line_size
            
            # 每 10000 行报告一次进度
            if line_num % 10000 == 0:
                print(f"  已处理 {line_num} 行...")
        
        out.close()
    
    print()
    print(f"分割完成! 共生成 {chunk_num + 1} 个文件")
    print()
    print("上传方式:")
    print("1. 逐个上传这些 part 文件")
    print("2. 全部上传后，我会自动合并")
    print()
    print("文件列表:")
    for i in range(chunk_num + 1):
        chunk_file = f"{base_name}_part{i:03d}.csv"
        size = os.path.getsize(chunk_file) / (1024*1024)
        print(f"  {chunk_file} ({size:.2f} MB)")

def merge_csv(base_name, output_file=None):
    """
    合并 CSV 分片
    
    Args:
        base_name: 基础文件名（不含 _partxxx.csv 后缀）
        output_file: 输出文件名，默认使用 base_name + _merged.csv
    """
    if output_file is None:
        output_file = f"{base_name}_merged.csv"
    
    chunk_num = 0
    with open(output_file, 'w', encoding='utf-8') as out:
        header_written = False
        
        while True:
            chunk_file = f"{base_name}_part{chunk_num:03d}.csv"
            if not os.path.exists(chunk_file):
                break
            
            print(f"合并: {chunk_file}")
            with open(chunk_file, 'r', encoding='utf-8', errors='ignore') as f:
                header = f.readline()
                if not header_written:
                    out.write(header)
                    header_written = True
                
                # 复制剩余内容
                for line in f:
                    out.write(line)
            
            chunk_num += 1
    
    print()
    print(f"合并完成: {output_file}")
    print(f"总大小: {os.path.getsize(output_file) / (1024*1024):.2f} MB")

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("CSV 文件分割/合并工具")
        print()
        print("用法:")
        print(f"  python {sys.argv[0]} split <文件.csv> [分片大小MB]")
        print(f"  python {sys.argv[0]} merge <基础文件名>")
        print()
        print("示例:")
        print(f"  python {sys.argv[0]} split SRS总表.csv 5")
        print(f"  python {sys.argv[0]} merge SRS总表")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == 'split':
        if len(sys.argv) < 3:
            print("错误: 请指定要分割的文件")
            sys.exit(1)
        input_file = sys.argv[2]
        chunk_size = int(sys.argv[3]) if len(sys.argv) > 3 else 5
        split_csv(input_file, chunk_size)
    
    elif command == 'merge':
        if len(sys.argv) < 3:
            print("错误: 请指定基础文件名")
            sys.exit(1)
        base_name = sys.argv[2]
        output_file = sys.argv[3] if len(sys.argv) > 3 else None
        merge_csv(base_name, output_file)
    
    else:
        print(f"未知命令: {command}")
        print("可用命令: split, merge")
