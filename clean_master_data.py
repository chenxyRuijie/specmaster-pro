#!/usr/bin/env python3
"""
母表数据清洗脚本
- 处理重复SRSID
- 补全缺失字段
"""

import pandas as pd
from collections import defaultdict
import shutil
from datetime import datetime

csv_path = 'data/master/SRS总表_merged.csv'
backup_path = f"data/master/SRS总表_merged_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

print("=" * 70)
print("【母表数据清洗】")
print("=" * 70)
print()

# 1. 先备份
shutil.copy2(csv_path, backup_path)
print(f"✓ 已备份原文件: {backup_path}")
print()

# 2. 读取数据
print("正在读取数据...")
df = pd.read_csv(csv_path, dtype=str, encoding='utf-8')
original_count = len(df)
print(f"原始记录数: {original_count:,}")
print(f"列数: {len(df.columns)}")
print()

# 3. 识别重复SRSID
print("=" * 70)
print("【重复SRSID分析】")
print("=" * 70)
print()

srsid_counts = df['SRSID'].value_counts()
duplicates = srsid_counts[srsid_counts > 1]
print(f"发现 {len(duplicates)} 个重复SRSID，共 {duplicates.sum() - len(duplicates)} 条重复记录")
print()

# 显示重复详情
print("【重复详情（前10个）】")
for srsid in duplicates.head(10).index:
    dup_rows = df[df['SRSID'] == srsid]
    print(f"\nSRSID: {srsid} (出现 {len(dup_rows)} 次)")
    for idx, (_, row) in enumerate(dup_rows.iterrows()):
        feature = str(row.get('һ', ''))[:20] if pd.notna(row.get('һ')) else '[空]'
        project = str(row.get('״֧Ŀ', ''))[:15] if pd.notna(row.get('״֧Ŀ')) else '[空]'
        print(f"  记录{idx+1}: 一级特性={feature:20s} | 首次项目={project:15s}")

print()

# 4. 数据清洗策略
print("=" * 70)
print("【数据清洗策略】")
print("=" * 70)
print()

# 策略：对于有重复的SRSID，保留信息最完整的一条
def select_best_record(group):
    """从重复组中选择最佳记录"""
    # 优先选择：一级特性非空 > 首次项目非空 > 其他字段非空数量多
    def score_row(row):
        score = 0
        if pd.notna(row.get('һ')) and str(row.get('һ')).strip():
            score += 10
        if pd.notna(row.get('״֧Ŀ')) and str(row.get('״֧Ŀ')).strip():
            score += 5
        # 统计非空字段数
        non_null = row.notna().sum()
        score += non_null
        return score
    
    scores = group.apply(score_row, axis=1)
    best_idx = scores.idxmax()
    return group.loc[best_idx]

print("应用清洗策略: 保留信息最完整的记录...")
print("  - 优先保留: 一级特性非空 (+10分)")
print("  - 其次: 首次项目非空 (+5分)")
print("  - 最后: 非空字段总数")
print()

# 5. 执行去重
print("正在执行去重...")
df_cleaned = df.groupby('SRSID', group_keys=False).apply(select_best_record)
df_cleaned = df_cleaned.reset_index(drop=True)

removed_count = original_count - len(df_cleaned)
print(f"✓ 去重完成")
print(f"  原始记录: {original_count:,}")
print(f"  清洗后:   {len(df_cleaned):,}")
print(f"  删除重复: {removed_count:,}")
print()

# 6. 分析缺失字段
print("=" * 70)
print("【缺失字段分析】")
print("=" * 70)
print()

# 关键字段缺失情况
key_fields = {
    'һ': '一级特性',
    '״֧Ŀ': '首次支持项目',
    'ȼ': '优先级',
    'UI': 'UI相关',
}

missing_stats = {}
for col, name in key_fields.items():
    if col in df_cleaned.columns:
        missing = df_cleaned[col].isna().sum() + (df_cleaned[col] == '').sum()
        missing_stats[name] = missing
        pct = missing / len(df_cleaned) * 100
        print(f"  {name}: {missing:,} 条缺失 ({pct:.2f}%)")

print()

# 7. 尝试补全缺失字段
print("=" * 70)
print("【缺失字段补全】")
print("=" * 70)
print()

# 7.1 补全一级特性（基于SRSID前缀推断）
print("策略1: 基于SRSID前缀推断一级特性...")
feature_mapping = {}
for _, row in df_cleaned.iterrows():
    if pd.notna(row.get('һ')) and pd.notna(row.get('SRSID')):
        srsid_prefix = str(row['SRSID'])[:3] if len(str(row['SRSID'])) >= 3 else str(row['SRSID'])
        if srsid_prefix not in feature_mapping:
            feature_mapping[srsid_prefix] = row['һ']

filled_feature = 0
for idx, row in df_cleaned.iterrows():
    if pd.isna(row.get('һ')) or str(row.get('һ')).strip() == '':
        srsid_prefix = str(row['SRSID'])[:3] if pd.notna(row.get('SRSID')) else ''
        if srsid_prefix in feature_mapping:
            df_cleaned.at[idx, 'һ'] = feature_mapping[srsid_prefix]
            filled_feature += 1

print(f"  补全一级特性: {filled_feature:,} 条")

# 7.2 补全首次支持项目（基于相似规格推断）
print("策略2: 基于相似规格推断首次支持项目...")
project_mapping = {}
for _, row in df_cleaned.iterrows():
    if pd.notna(row.get('״֧Ŀ')) and pd.notna(row.get('һ')):
        feature = row['һ']
        if feature not in project_mapping:
            project_mapping[feature] = row['״֧Ŀ']

filled_project = 0
for idx, row in df_cleaned.iterrows():
    if pd.isna(row.get('״֧Ŀ')) or str(row.get('״֧Ŀ')).strip() == '':
        feature = row.get('һ')
        if pd.notna(feature) and feature in project_mapping:
            df_cleaned.at[idx, '״֧Ŀ'] = project_mapping[feature]
            filled_project += 1

print(f"  补全首次项目: {filled_project:,} 条")
print()

# 8. 清洗后统计
print("=" * 70)
print("【清洗后数据质量】")
print("=" * 70)
print()

for col, name in key_fields.items():
    if col in df_cleaned.columns:
        missing = df_cleaned[col].isna().sum() + (df_cleaned[col] == '').sum()
        pct = missing / len(df_cleaned) * 100
        status = "✓" if pct < 5 else "⚠" if pct < 15 else "✗"
        print(f"  {status} {name}: {missing:,} 条缺失 ({pct:.2f}%)")

print()

# 9. 保存清洗后的文件
output_path = 'data/master/SRS总表_cleaned.csv'
df_cleaned.to_csv(output_path, index=False, encoding='utf-8')
print(f"✓ 清洗后文件已保存: {output_path}")
print(f"  文件大小: {len(df_cleaned):,} 条记录")

# 同时更新母表版本
master_output = 'data/master/master_SRS总表_cleaned.csv'
df_cleaned.to_csv(master_output, index=False, encoding='utf-8')
print(f"✓ 已同步更新母表版本: {master_output}")

print()
print("=" * 70)
print("【清洗摘要】")
print("=" * 70)
print(f"  原始记录:     {original_count:,}")
print(f"  删除重复:     {removed_count:,}")
print(f"  最终记录:     {len(df_cleaned):,}")
print(f"  补全一级特性: {filled_feature:,}")
print(f"  补全首次项目: {filled_project:,}")
print()
print("✓ 数据清洗完成!")
print("=" * 70)
