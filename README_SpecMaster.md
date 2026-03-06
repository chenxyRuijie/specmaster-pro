# SpecMaster - 交换机规格表管理系统

管理专业线规格总表和项目规格表，提供版本控制、校验和报告功能。

## 目录结构

```
.
├── specmaster.py          # 核心管理脚本
├── data/
│   ├── master/            # 规格总表历史版本
│   ├── projects/          # 各项目规格表
│   └── metadata.json      # 元数据索引
└── reports/               # 校验报告
```

## 快速开始

### 1. 导入规格总表

```bash
python specmaster.py import-master /path/to/专业线规格总表.xlsx --version v2024.3
```

### 2. 创建新项目

```bash
# 基于当前母表创建空项目表
python specmaster.py create-project Project_A
```

或者导入已有项目表：

```bash
python specmaster.py import-project Project_B /path/to/项目B规格表.xlsx
```

### 3. 校验项目

```bash
python specmaster.py validate Project_A
```

### 4. 查看列表

```bash
# 查看所有项目
python specmaster.py list

# 查看母表版本历史
python specmaster.py list --masters
```

### 5. 比较版本

```bash
# 查看两个母表版本的差异（新增/删除的规格）
python specmaster.py compare v2024.2 v2024.3
```

## Python 依赖

```bash
pip install pandas openpyxl
```

## 支持的文件格式

- `.xlsx` / `.xls` - Excel 文件
- `.csv` - CSV 文件

## 校验规则

系统会自动执行以下校验：

1. **规格ID存在性** - 项目表中的规格ID必须存在于母表
2. **重复检测** - 项目表内无重复规格
3. **空值检查** - 标记所有空值字段（警告级别）

## 下一步扩展

- [ ] Web 界面管理
- [ ] 支持矩阵可视化
- [ ] 自动同步母表更新到项目
- [ ] CI/CD 集成
