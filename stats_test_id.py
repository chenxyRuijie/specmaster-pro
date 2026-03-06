#!/usr/bin/env python3
"""
统计有脚本ID的规格占比
"""

import pandas as pd

df = pd.read_csv('data/master/SRS总表_final.csv', dtype=str)

# 列33是测试脚本ID
test_id_col = df.columns[33]

print(f"总规格数：{len(df):,}")
print()

# 统计有脚本ID的（非空且不是乱码"ա"的）
has_test_id = df[test_id_col].notna() & (df[test_id_col] != '') & (df[test_id_col] != 'ա')
no_test_id = ~has_test_id

print(f"有脚本ID：{has_test_id.sum():,} ({has_test_id.sum()/len(df)*100:.2f}%)")
print(f"无脚本ID：{no_test_id.sum():,} ({no_test_id.sum()/len(df)*100:.2f}%)")
print()

# 显示一些有脚本ID的示例
print("有脚本ID的示例：")
sample_with_id = df[has_test_id][test_id_col].head(10).tolist()
for i, sid in enumerate(sample_with_id, 1):
    print(f"  {i}. {sid}")

print()
print("无脚本ID的情况：")
print(f"  空值：{df[test_id_col].isna().sum():,}")
print(f"  空字符串：{(df[test_id_col] == '').sum():,}")
print(f"  乱码('ա')：{(df[test_id_col] == 'ա').sum():,}")
