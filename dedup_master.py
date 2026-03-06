#!/usr/bin/env python3
"""
母表数据清洗 - 完全去重版
"""

import pandas as pd
from datetime import datetime

csv_path = 'data/master/SRS总表_merged.csv'

print("=" * 70)
print("【母表完全去重处理】")
print("=" * 70)
print()

# 读取数据
df = pd.read_csv(csv_path, dtype=str, encoding='utf-8')
print(f"原始记录数: {len(df):,}")

# 找到SRSID列（第6列）
srsid_col_name = df.columns[6]
print(f"SRSID列名: {srsid_col_name}")
print()

# 检查重复
srsid_counts = df[srsid_col_name].value_counts()
duplicates = srsid_counts[srsid_counts > 1]
print(f"重复SRSID数量: {len(duplicates)}")
print(f"涉及重复记录: {duplicates.sum() - len(duplicates)} 条")
print()

# 去重策略：保留第一条（或者可以根据需要改为保留最完整的）
print("执行去重: 保留每条SRSID的第一条记录...")
df_deduped = df.drop_duplicates(subset=[srsid_col_name], keep='first')

removed = len(df) - len(df_deduped)
print(f"✓ 去重完成，删除 {removed} 条重复记录")
print(f"  剩余记录: {len(df_deduped):,}")
print()

# 验证
final_unique = df_deduped[srsid_col_name].nunique()
print(f"唯一SRSID验证: {final_unique:,} / {len(df_deduped):,}")
if final_unique == len(df_deduped):
    print("  ✓ 重复已完全清除")
else:
    print(f"  ⚠ 仍有 {len(df_deduped) - final_unique} 个重复")
print()

# 保存
output_path = 'data/master/SRS总表_final.csv'
df_deduped.to_csv(output_path, index=False, encoding='utf-8')
print(f"✓ 已保存: {output_path}")
print(f"  文件大小: {len(df_deduped):,} 条记录")
