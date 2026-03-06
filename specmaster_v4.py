#!/usr/bin/env python3
"""
SpecMaster v4 - 大文件优化版
支持专业线规格总表 + 项目规格表（多型号支持矩阵）
优化点：分块读取、流式处理、内存友好
"""

import pandas as pd
import json
import os
import sys
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple, Iterator
from collections import defaultdict, Counter
import hashlib
import tempfile
import shutil

class SpecMasterV4:
    """规格表管理核心类 - v4 (大文件优化版)"""
    
    # 分块读取大小（行数）
    CHUNK_SIZE = 5000
    
    # 大文件阈值（MB）
    LARGE_FILE_THRESHOLD = 50
    
    # 母表关键列（SRS标准格式）
    MASTER_KEY_COLUMNS = {
        'spec_id': ['SRSID', '规格ID', 'SpecID', 'SRS_ID'],
        'spec_code': ['规格编号', 'SpecCode', 'Spec编号', '规格号'],
        'component': ['组件名', 'Component', '模块', '组件'],
        'feature_levels': ['一级特性', '二级特性', '三级特性', '四级特性', '五级特性', '六级特性'],
        'first_project': ['首次支持项目', 'FirstProject', '首项目', '首次支持'],
        'priority': ['优先级', 'Priority', '优先级'],
        'test_case_id': ['用例ID', 'TestCaseID', '测试用例ID'],
        'test_case_pkg': ['用例包', 'TestCasePkg', '测试包'],
        'test_case_name': ['用例名称', 'TestCaseName'],
        'test_steps': ['测试步骤', 'TestSteps', '步骤'],
        'expected_result': ['期望结果', 'ExpectedResult', '预期结果'],
        'validity': ['规格有效性/自动化性', '有效性', '自动化性'],
    }
    
    # 支持状态枚举值
    SUPPORT_STATUS = {
        'passed': ['Y_PASS', 'PASS', '通过', 'Y(客户)_PASS', 'Y（客户）_PASS', 'Y'],
        'failed': ['N_FAIL', 'FAIL', '不通过', '失败', 'N'],
        'partial': ['PARTIAL', '部分支持', 'Y_部分', '部分'],
        'pending': ['PENDING', '待验证', 'Y_未下发_维护中', '未闭环', '维护中'],
        'not_supported': ['N/A', '不支持', 'NA', 'NA'],
    }
    
    def __init__(self, base_path: str = "."):
        self.base_path = Path(base_path)
        self.data_dir = self.base_path / "data"
        self.master_dir = self.data_dir / "master"
        self.projects_dir = self.data_dir / "projects"
        self.reports_dir = self.base_path / "reports"
        self.temp_dir = self.base_path / ".temp"
        
        for d in [self.data_dir, self.master_dir, self.projects_dir, self.reports_dir, self.temp_dir]:
            d.mkdir(parents=True, exist_ok=True)
        
        self.meta_file = self.data_dir / "metadata.json"
        self.metadata = self._load_metadata()
    
    def _load_metadata(self) -> Dict:
        if self.meta_file.exists():
            with open(self.meta_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {"master": {}, "projects": {}, "history": []}
    
    def _save_metadata(self):
        with open(self.meta_file, 'w', encoding='utf-8') as f:
            json.dump(self.metadata, f, ensure_ascii=False, indent=2)
    
    def _compute_hash(self, filepath: Path) -> str:
        """计算文件哈希（流式）"""
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        return sha256.hexdigest()[:16]
    
    def _get_file_size_mb(self, filepath: Path) -> float:
        """获取文件大小（MB）"""
        return filepath.stat().st_size / (1024 * 1024)
    
    def _is_large_file(self, filepath: Path) -> bool:
        """判断是否为大文件"""
        return self._get_file_size_mb(filepath) > self.LARGE_FILE_THRESHOLD
    
    def _read_table_streaming(self, filepath: Path, columns: List[str] = None, 
                               chunksize: int = None) -> Iterator[pd.DataFrame]:
        """
        流式读取表格（大文件优化）
        
        Args:
            filepath: 文件路径
            columns: 只读取指定列
            chunksize: 分块大小（默认使用类配置）
        """
        ext = filepath.suffix.lower()
        chunksize = chunksize or self.CHUNK_SIZE
        
        if ext == '.csv':
            return pd.read_csv(
                filepath, 
                usecols=columns,
                chunksize=chunksize,
                dtype=str,  # 统一按字符串读取，避免类型推断开销
                low_memory=False
            )
        elif ext in ['.xlsx', '.xls']:
            engine = 'xlrd' if ext == '.xls' else 'openpyxl'
            # xlsx 不支持真正的 chunksize，但可以用 iterator
            return pd.read_excel(
                filepath,
                engine=engine,
                usecols=columns,
                dtype=str,
                iterator=True
            )
        else:
            raise ValueError(f"不支持的文件格式: {ext}")
    
    def _read_table_head(self, filepath: Path, nrows: int = 100) -> pd.DataFrame:
        """只读取表头部分（用于列识别）"""
        ext = filepath.suffix.lower()
        
        if ext == '.csv':
            return pd.read_csv(filepath, nrows=nrows, dtype=str)
        elif ext in ['.xlsx', '.xls']:
            engine = 'xlrd' if ext == '.xls' else 'openpyxl'
            return pd.read_excel(filepath, engine=engine, nrows=nrows, dtype=str)
        else:
            raise ValueError(f"不支持的文件格式: {ext}")
    
    def _detect_columns(self, df_sample: pd.DataFrame, is_master: bool = True) -> Dict[str, any]:
        """基于样本自动识别表格中的关键列"""
        detected = {
            'core': {},
            'product_models': [],
            'project_meta': []
        }
        
        df_cols = list(df_sample.columns)
        df_cols_lower = {str(c).lower().replace(' ', ''): c for c in df_sample.columns}
        
        # 识别核心列
        for key, candidates in self.MASTER_KEY_COLUMNS.items():
            for cand in candidates:
                if cand in df_sample.columns:
                    detected['core'][key] = cand
                    break
                # 模糊匹配
                cand_normalized = cand.lower().replace(' ', '').replace('_', '')
                for col_lower, col_orig in df_cols_lower.items():
                    if cand_normalized in col_lower or col_lower in cand_normalized:
                        detected['core'][key] = col_orig
                        break
        
        # 识别项目表特有的产品型号列（匹配括号内的型号）
        for col in df_cols:
            col_str = str(col)
            if re.search(r'\([A-Z0-9+]+\)', col_str):
                detected['product_models'].append(col)
            elif re.match(r'^[A-Z0-9]+[-_][A-Z0-9]', col_str):
                detected['product_models'].append(col)
        
        # 识别项目管理相关列
        project_meta_patterns = ['闭环', '状态', '备注', '进度', '责任人', '负责', '计划']
        for col in df_cols:
            for pattern in project_meta_patterns:
                if pattern in str(col):
                    detected['project_meta'].append(col)
                    break
        
        return detected
    
    def _parse_support_status(self, value) -> str:
        """解析支持状态"""
        if pd.isna(value) or value == '' or str(value).strip() == '':
            return 'unknown'
        
        val = str(value).strip().upper()
        
        for status, patterns in self.SUPPORT_STATUS.items():
            for pattern in patterns:
                if pattern.upper() in val or val in pattern.upper():
                    return status
        
        if val.startswith('Y'):
            return 'passed'
        elif val.startswith('N'):
            return 'not_supported'
        
        return 'unknown'
    
    # ==================== 流式母表管理 ====================
    
    def import_master(self, source_path: str, version_tag: str = None, 
                      description: str = None) -> Dict:
        """
        导入规格总表（支持大文件）
        
        优化策略：
        1. 先读取小样本来识别列
        2. 流式处理大文件，分块统计
        3. 增量写入缓存，避免内存峰值
        """
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"源文件不存在: {source_path}")
        
        file_size_mb = self._get_file_size_mb(src)
        is_large = self._is_large_file(src)
        
        if not version_tag:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            version_tag = f"v_{timestamp}"
        
        ext = src.suffix
        target_path = self.master_dir / f"master_{version_tag}{ext}"
        
        # 复制文件
        shutil.copy2(src, target_path)
        
        # 先读取样本识别列
        df_sample = self._read_table_head(target_path, nrows=100)
        cols = self._detect_columns(df_sample, is_master=True)
        
        # 流式统计
        stats = self._analyze_master_streaming(target_path, cols, is_large)
        
        file_hash = self._compute_hash(target_path)
        
        self.metadata["master"][version_tag] = {
            "file": str(target_path),
            "hash": file_hash,
            "imported_at": datetime.now().isoformat(),
            "row_count": stats["total_specs"],
            "file_size_mb": round(file_size_mb, 2),
            "is_large_file": is_large,
            "columns": list(df_sample.columns),
            "detected_cols": cols,
            "stats": stats,
            "source": str(src),
            "description": description
        }
        self.metadata["current_master"] = version_tag
        
        self._add_history("IMPORT_MASTER", f"导入母表 {version_tag} ({'大文件' if is_large else '普通'})", {
            "version": version_tag, 
            "rows": stats["total_specs"],
            "size_mb": round(file_size_mb, 2)
        })
        
        self._save_metadata()
        
        return {
            "success": True,
            "version": version_tag,
            "rows": stats["total_specs"],
            "file_size_mb": round(file_size_mb, 2),
            "is_large_file": is_large,
            "columns": list(df_sample.columns),
            "detected_cols": cols,
            "stats": stats
        }
    
    def _analyze_master_streaming(self, filepath: Path, cols: Dict, is_large: bool) -> Dict:
        """
        流式分析母表统计信息
        
        大文件优化：分块处理，只统计必要信息
        """
        stats = {
            "total_specs": 0,
            "columns_count": 0,
            "components": defaultdict(int),
            "priority_distribution": defaultdict(int),
            "processed_chunks": 0
        }
        
        # 只读取需要的列
        core_cols = cols.get('core', {})
        needed_cols = []
        if 'component' in core_cols:
            needed_cols.append(core_cols['component'])
        if 'priority' in core_cols:
            needed_cols.append(core_cols['priority'])
        
        try:
            if is_large and filepath.suffix.lower() == '.csv':
                # CSV 真正流式处理
                for chunk in self._read_table_streaming(filepath, columns=needed_cols if needed_cols else None):
                    stats["total_specs"] += len(chunk)
                    stats["columns_count"] = len(chunk.columns)
                    stats["processed_chunks"] += 1
                    
                    if 'component' in core_cols:
                        comp_col = core_cols['component']
                        if comp_col in chunk.columns:
                            for val in chunk[comp_col].dropna():
                                stats["components"][val] += 1
                    
                    if 'priority' in core_cols:
                        pri_col = core_cols['priority']
                        if pri_col in chunk.columns:
                            for val in chunk[pri_col].dropna():
                                stats["priority_distribution"][val] += 1
            else:
                # Excel 或普通文件，按 chunk_size 分批
                df_iter = self._read_table_streaming(filepath, columns=needed_cols if needed_cols else None)
                for chunk in df_iter:
                    stats["total_specs"] += len(chunk)
                    stats["columns_count"] = len(chunk.columns)
                    stats["processed_chunks"] += 1
                    
                    if 'component' in core_cols:
                        comp_col = core_cols['component']
                        if comp_col in chunk.columns:
                            for val in chunk[comp_col].dropna():
                                stats["components"][val] += 1
                    
                    if 'priority' in core_cols:
                        pri_col = core_cols['priority']
                        if pri_col in chunk.columns:
                            for val in chunk[pri_col].dropna():
                                stats["priority_distribution"][val] += 1
                    
                    # 每处理10个chunk报告一次进度
                    if stats["processed_chunks"] % 10 == 0:
                        print(f"  已处理 {stats['processed_chunks']} 块，共 {stats['total_specs']} 行...")
                        
        except Exception as e:
            print(f"警告: 流式处理出错，尝试全量读取: {e}")
            # 降级处理：全量读取
            df = self._read_table_head(filepath, nrows=None)
            stats["total_specs"] = len(df)
            stats["columns_count"] = len(df.columns)
            
            if 'component' in core_cols:
                comp_col = core_cols['component']
                if comp_col in df.columns:
                    stats["components"] = df[comp_col].value_counts().to_dict()
            
            if 'priority' in core_cols:
                pri_col = core_cols['priority']
                if pri_col in df.columns:
                    stats["priority_distribution"] = df[pri_col].value_counts().to_dict()
        
        # 转换 defaultdict 为普通 dict
        return {
            "total_specs": stats["total_specs"],
            "columns_count": stats["columns_count"],
            "components": dict(sorted(stats["components"].items(), key=lambda x: x[1], reverse=True)[:20]),
            "priority_distribution": dict(stats["priority_distribution"]),
            "processed_chunks": stats["processed_chunks"]
        }
    
    # ==================== 流式项目规格表管理 ====================
    
    def import_project(self, project_name: str, source_path: str,
                       master_version: str = None) -> Dict:
        """
        导入项目规格表（大文件优化）
        自动识别产品型号列
        """
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"源文件不存在: {source_path}")
        
        file_size_mb = self._get_file_size_mb(src)
        is_large = self._is_large_file(src)
        
        if not master_version:
            master_version = self.metadata.get("current_master")
        
        project_dir = self.projects_dir / project_name
        project_dir.mkdir(exist_ok=True)
        
        ext = src.suffix
        target_path = project_dir / f"{project_name}_specs{ext}"
        
        shutil.copy2(src, target_path)
        
        # 先读取样本识别列
        df_sample = self._read_table_head(target_path, nrows=100)
        cols = self._detect_columns(df_sample, is_master=False)
        
        # 流式分析
        project_stats = self._analyze_project_streaming(target_path, cols, is_large)
        
        self.metadata["projects"][project_name] = {
            "imported_at": datetime.now().isoformat(),
            "master_version": master_version,
            "file": str(target_path),
            "file_size_mb": round(file_size_mb, 2),
            "is_large_file": is_large,
            "status": "active",
            "spec_count": project_stats["total_specs"],
            "columns": list(df_sample.columns),
            "detected_cols": cols,
            "product_models": cols.get('product_models', []),
            "stats": project_stats
        }
        
        self._add_history("IMPORT_PROJECT", f"导入项目 {project_name} ({'大文件' if is_large else '普通'})", {
            "project": project_name, 
            "spec_count": project_stats["total_specs"],
            "products": cols.get('product_models', [])
        })
        
        self._save_metadata()
        
        return {
            "success": True,
            "project": project_name,
            "spec_count": project_stats["total_specs"],
            "file_size_mb": round(file_size_mb, 2),
            "is_large_file": is_large,
            "product_models": cols.get('product_models', []),
            "file": str(target_path),
            "stats": project_stats
        }
    
    def _analyze_project_streaming(self, filepath: Path, cols: Dict, is_large: bool) -> Dict:
        """流式分析项目表统计信息"""
        stats = {
            "total_specs": 0,
            "product_coverage": {},
            "closure_status": defaultdict(int),
            "processed_chunks": 0
        }
        
        product_models = cols.get('product_models', [])
        
        # 初始化产品覆盖统计
        for model_col in product_models:
            stats["product_coverage"][str(model_col)] = defaultdict(int)
        
        # 确定需要读取的列
        needed_cols = []
        core_cols = cols.get('core', {})
        
        if 'spec_id' in core_cols:
            needed_cols.append(core_cols['spec_id'])
        
        for model_col in product_models:
            needed_cols.append(model_col)
        
        for meta_col in cols.get('project_meta', []):
            if '闭环' in str(meta_col):
                needed_cols.append(meta_col)
        
        try:
            chunk_iter = self._read_table_streaming(filepath, columns=needed_cols if needed_cols else None)
            
            for chunk in chunk_iter:
                stats["total_specs"] += len(chunk)
                stats["processed_chunks"] += 1
                
                # 统计各型号的支持情况
                for model_col in product_models:
                    model_name = str(model_col)
                    if model_col in chunk.columns:
                        for val in chunk[model_col]:
                            status = self._parse_support_status(val)
                            stats["product_coverage"][model_name][status] += 1
                
                # 统计闭环状态
                for meta_col in cols.get('project_meta', []):
                    if '闭环' in str(meta_col) and meta_col in chunk.columns:
                        for val in chunk[meta_col].dropna():
                            stats["closure_status"][str(val)] += 1
                
                if stats["processed_chunks"] % 10 == 0:
                    print(f"  已处理 {stats['processed_chunks']} 块，共 {stats['total_specs']} 行...")
                    
        except Exception as e:
            print(f"警告: 流式处理出错，尝试全量读取: {e}")
            df = self._read_table_head(filepath, nrows=None)
            stats["total_specs"] = len(df)
            
            for model_col in product_models:
                model_name = str(model_col)
                if model_col in df.columns:
                    for val in df[model_col]:
                        status = self._parse_support_status(val)
                        stats["product_coverage"][model_name][status] += 1
        
        # 转换数据结构
        return {
            "total_specs": stats["total_specs"],
            "product_coverage": {k: dict(v) for k, v in stats["product_coverage"].items()},
            "closure_status": dict(stats["closure_status"]),
            "processed_chunks": stats["processed_chunks"]
        }
    
    # ==================== 流式验收测试 ====================
    
    def validate_project(self, project_name: str, strict_mode: bool = False) -> Dict:
        """
        项目规格验收测试（大文件优化版）
        
        优化策略：
        1. 母表和项目表分块处理，不同时全量加载
        2. 先加载母表ID索引到内存（ID列通常不大）
        3. 流式遍历项目表进行校验
        """
        if project_name not in self.metadata["projects"]:
            raise ValueError(f"项目不存在: {project_name}")
        
        project_info = self.metadata["projects"][project_name]
        master_version = project_info.get("master_version")
        
        if not master_version or master_version not in self.metadata["master"]:
            return {"error": "关联的母表版本不存在"}
        
        master_info = self.metadata["master"][master_version]
        proj_cols = project_info.get("detected_cols", {})
        master_cols = master_info.get("detected_cols", {})
        
        # 流式校验
        errors, warnings = self._validate_streaming(
            Path(master_info["file"]), 
            Path(project_info["file"]),
            master_cols, proj_cols,
            strict_mode
        )
        
        # 生成产品矩阵（流式统计）
        product_matrix = self._generate_product_matrix_streaming(
            Path(project_info["file"]), proj_cols
        )
        
        # 计算覆盖度（使用索引方式，避免全量加载）
        coverage = self._calculate_coverage_streaming(
            Path(master_info["file"]),
            Path(project_info["file"]),
            master_cols, proj_cols
        )
        
        # 生成报告
        report = {
            "project": project_name,
            "validated_at": datetime.now().isoformat(),
            "master_version": master_version,
            "is_large_file": project_info.get("is_large_file", False),
            "summary": {
                "total_specs": project_info.get("spec_count", 0),
                "errors": len(errors),
                "warnings": len(warnings),
                "product_models": [str(m) for m in proj_cols.get('product_models', [])],
                "coverage": coverage
            },
            "errors": errors,
            "warnings": warnings,
            "product_matrix": product_matrix,
            "recommendations": self._generate_recommendations(errors, warnings, coverage)
        }
        
        # 保存报告
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_file = self.reports_dir / f"validation_{project_name}_{timestamp}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        
        self._generate_text_report(report, report_file.with_suffix('.txt'))
        
        return report
    
    def _validate_streaming(self, master_path: Path, project_path: Path,
                           master_cols: Dict, proj_cols: Dict,
                           strict_mode: bool) -> Tuple[List, List]:
        """流式校验 - 核心优化"""
        errors = []
        warnings = []
        
        master_core = master_cols.get('core', master_cols)
        proj_core = proj_cols.get('core', proj_cols)
        
        # 步骤1: 加载母表ID索引（只加载ID列，内存友好）
        master_ids = set()
        orphan_check_enabled = False
        
        if 'spec_id' in proj_core and 'spec_id' in master_core:
            master_id_col = master_core['spec_id']
            proj_id_col = proj_core['spec_id']
            
            try:
                print("  正在建立母表索引...")
                master_iter = self._read_table_streaming(master_path, columns=[master_id_col])
                for chunk in master_iter:
                    if master_id_col in chunk.columns:
                        master_ids.update(chunk[master_id_col].dropna().astype(str))
                print(f"  母表索引完成: {len(master_ids)} 条规格")
                orphan_check_enabled = True
            except Exception as e:
                print(f"  警告: 无法加载母表索引: {e}")
        
        # 步骤2: 流式遍历项目表进行校验
        duplicate_checker = {}  # 规格编号 -> 次数
        orphan_ids = set()
        missing_tc_specs = set()  # 缺测试用例的规格
        unclosed_count = 0
        product_status_missing = defaultdict(int)  # 型号 -> 缺失数
        
        proj_id_col = proj_core.get('spec_id')
        proj_code_col = proj_core.get('spec_code')
        proj_tc_col = proj_core.get('test_case_id')
        product_models = proj_cols.get('product_models', [])
        
        needed_cols = [c for c in [proj_id_col, proj_code_col, proj_tc_col] if c]
        needed_cols.extend(product_models)
        for meta_col in proj_cols.get('project_meta', []):
            if '闭环' in str(meta_col):
                needed_cols.append(meta_col)
        
        print("  正在流式校验项目表...")
        total_rows = 0
        
        try:
            proj_iter = self._read_table_streaming(project_path, columns=needed_cols if needed_cols else None)
            chunk_count = 0
            
            for chunk in proj_iter:
                total_rows += len(chunk)
                chunk_count += 1
                
                # 1. 检查孤儿规格（母表不存在）
                if orphan_check_enabled and proj_id_col and proj_id_col in chunk.columns:
                    for idx, row in chunk.iterrows():
                        spec_id = str(row.get(proj_id_col, ''))
                        if spec_id and spec_id not in master_ids:
                            orphan_ids.add(spec_id)
                
                # 2. 检查重复规格编号
                if proj_code_col and proj_code_col in chunk.columns:
                    for code in chunk[proj_code_col].dropna():
                        duplicate_checker[str(code)] = duplicate_checker.get(str(code), 0) + 1
                
                # 3. 检查测试用例完整性
                if proj_tc_col and proj_tc_col in chunk.columns:
                    for idx, row in chunk.iterrows():
                        tc_id = row.get(proj_tc_col)
                        # 如果缺测试用例ID，检查是否有支持状态
                        if pd.isna(tc_id) or str(tc_id).strip() == '':
                            spec_id = row.get(proj_id_col, idx)
                            # 检查任一型号是否支持
                            for model_col in product_models:
                                if model_col in chunk.columns:
                                    status = self._parse_support_status(row.get(model_col))
                                    if status in ['passed', 'partial']:
                                        missing_tc_specs.add(str(spec_id))
                                        break
                
                # 4. 检查产品支持状态缺失
                for model_col in product_models:
                    if model_col in chunk.columns:
                        missing = chunk[chunk[model_col].isna() | (chunk[model_col] == '')]
                        product_status_missing[str(model_col)] += len(missing)
                
                # 5. 检查闭环状态
                for meta_col in proj_cols.get('project_meta', []):
                    if '闭环' in str(meta_col) and meta_col in chunk.columns:
                        unclosed = chunk[~chunk[meta_col].isin(['闭环', '已闭环', 'Closed'])]
                        unclosed_count += len(unclosed)
                
                if chunk_count % 10 == 0:
                    print(f"    已处理 {chunk_count} 块，{total_rows} 行...")
                    
        except Exception as e:
            print(f"  警告: 流式校验出错: {e}")
        
        print(f"  校验完成，共处理 {total_rows} 行")
        
        # 汇总错误和警告
        if orphan_ids:
            errors.append({
                "type": "ORPHAN_SPEC",
                "level": "error",
                "message": f"发现 {len(orphan_ids)} 条母表不存在的规格",
                "spec_ids": list(orphan_ids)[:20],
                "suggestion": "这些规格可能是新增规格，需要同步到母表"
            })
        
        duplicates = {k: v for k, v in duplicate_checker.items() if v > 1}
        if duplicates:
            errors.append({
                "type": "DUPLICATE_SPEC",
                "level": "error",
                "message": f"发现 {len(duplicates)} 条重复规格编号",
                "spec_codes": list(duplicates.keys())[:10]
            })
        
        for model, count in product_status_missing.items():
            if count > 0:
                warnings.append({
                    "type": "MISSING_SUPPORT_STATUS",
                    "level": "warning",
                    "product": model,
                    "message": f"{model} 有 {count} 条规格未填写支持状态"
                })
        
        if missing_tc_specs:
            warnings.append({
                "type": "MISSING_TESTCASE",
                "level": "warning",
                "message": f"发现 {len(missing_tc_specs)} 条已支持规格缺少测试用例ID"
            })
        
        if unclosed_count > 0:
            warnings.append({
                "type": "UNCLOSED_SPECS",
                "level": "warning",
                "message": f"发现 {unclosed_count} 条规格未闭环"
            })
        
        return errors, warnings
    
    def _generate_product_matrix_streaming(self, project_path: Path, proj_cols: Dict) -> Dict:
        """流式生成产品支持矩阵"""
        matrix = {}
        product_models = proj_cols.get('product_models', [])
        
        for model_col in product_models:
            matrix[str(model_col)] = defaultdict(int)
        
        try:
            proj_iter = self._read_table_streaming(project_path, columns=product_models if product_models else None)
            for chunk in proj_iter:
                for model_col in product_models:
                    if model_col in chunk.columns:
                        model_name = str(model_col)
                        for val in chunk[model_col]:
                            status = self._parse_support_status(val)
                            matrix[model_name][status] += 1
        except Exception as e:
            print(f"  警告: 生成产品矩阵出错: {e}")
        
        # 转换为标准格式
        result = {}
        for model, counts in matrix.items():
            result[model] = {
                "passed": counts.get('passed', 0),
                "failed": counts.get('failed', 0),
                "partial": counts.get('partial', 0),
                "pending": counts.get('pending', 0),
                "not_supported": counts.get('not_supported', 0),
                "unknown": counts.get('unknown', 0)
            }
        return result
    
    def _calculate_coverage_streaming(self, master_path: Path, project_path: Path,
                                     master_cols: Dict, proj_cols: Dict) -> Dict:
        """流式计算覆盖度"""
        coverage = {"overall": {}}
        
        master_core = master_cols.get('core', master_cols)
        proj_core = proj_cols.get('core', proj_cols)
        
        if 'spec_id' not in proj_core or 'spec_id' not in master_core:
            return coverage
        
        master_id_col = master_core['spec_id']
        proj_id_col = proj_core['spec_id']
        
        # 加载母表ID
        master_ids = set()
        master_total = 0
        try:
            master_iter = self._read_table_streaming(master_path, columns=[master_id_col])
            for chunk in master_iter:
                master_total += len(chunk)
                if master_id_col in chunk.columns:
                    master_ids.update(chunk[master_id_col].dropna().astype(str))
        except Exception as e:
            print(f"  警告: 计算母表覆盖度出错: {e}")
        
        # 加载项目ID
        project_ids = set()
        project_total = 0
        try:
            proj_iter = self._read_table_streaming(project_path, columns=[proj_id_col])
            for chunk in proj_iter:
                project_total += len(chunk)
                if proj_id_col in chunk.columns:
                    project_ids.update(chunk[proj_id_col].dropna().astype(str))
        except Exception as e:
            print(f"  警告: 计算项目覆盖度出错: {e}")
        
        coverage["overall"] = {
            "master_total": master_total,
            "project_specs": project_total,
            "covered_in_master": len(project_ids & master_ids),
            "new_specs": len(project_ids - master_ids)
        }
        
        return coverage
    
    def _generate_recommendations(self, errors: List, warnings: List, coverage: Dict) -> List[str]:
        """生成改进建议"""
        recommendations = []
        
        if errors:
            recommendations.append(f"【紧急】优先处理 {len(errors)} 个错误")
        
        if warnings:
            warning_types = set(w['type'] for w in warnings)
            if 'MISSING_SUPPORT_STATUS' in warning_types:
                recommendations.append("【建议】完善产品支持状态信息")
            if 'MISSING_TESTCASE' in warning_types:
                recommendations.append("【建议】为已支持规格补充测试用例")
            if 'UNCLOSED_SPECS' in warning_types:
                recommendations.append("【建议】推进未闭环规格的验收工作")
        
        return recommendations
    
    def _generate_text_report(self, report: Dict, filepath: Path):
        """生成文本格式的可读报告"""
        lines = [
            "=" * 70,
            f"规格验收测试报告 - {report['project']}",
            f"生成时间: {report['validated_at']}",
            f"母表版本: {report['master_version']}",
            f"文件类型: {'大文件(流式处理)' if report.get('is_large_file') else '普通文件'}",
            "=" * 70,
            "",
            "【概览】",
            f"项目规格总数: {report['summary']['total_specs']}",
            f"错误数: {report['summary']['errors']}",
            f"警告数: {report['summary']['warnings']}",
            f"涉及产品型号: {', '.join(report['summary']['product_models'])}",
            "",
        ]
        
        # 产品支持矩阵
        if report.get('product_matrix'):
            lines.extend(["【产品支持矩阵】", ""])
            for model, stats in report['product_matrix'].items():
                passed = stats.get('passed', 0)
                total = sum(stats.values())
                rate = round(passed / total * 100, 1) if total > 0 else 0
                lines.append(f"  {model}:")
                lines.append(f"    通过: {stats.get('passed', 0)} | 失败: {stats.get('failed', 0)} | 部分: {stats.get('partial', 0)}")
                lines.append(f"    待验证: {stats.get('pending', 0)} | 不支持: {stats.get('not_supported', 0)} | 未填写: {stats.get('unknown', 0)}")
                lines.append(f"    通过率: {rate}%")
            lines.append("")
        
        # 错误详情
        if report['errors']:
            lines.extend(["【错误详情】", ""])
            for err in report['errors']:
                lines.append(f"[ERROR] {err['type']}: {err['message']}")
                if err.get('suggestion'):
                    lines.append(f"  建议: {err['suggestion']}")
            lines.append("")
        
        # 警告详情
        if report['warnings']:
            lines.extend(["【警告详情】", ""])
            for warn in report['warnings']:
                lines.append(f"[WARNING] {warn['type']}: {warn['message']}")
            lines.append("")
        
        # 覆盖度
        if report['summary']['coverage'].get('overall'):
            ov = report['summary']['coverage']['overall']
            lines.extend(["【覆盖度分析】", ""])
            lines.append(f"  母表规格总数: {ov['master_total']}")
            lines.append(f"  项目包含规格: {ov['project_specs']}")
            lines.append(f"  母表已有规格: {ov['covered_in_master']}")
            lines.append(f"  项目新增规格: {ov['new_specs']}")
            lines.append("")
        
        # 改进建议
        if report['recommendations']:
            lines.extend(["【改进建议】", ""])
            for rec in report['recommendations']:
                lines.append(f"• {rec}")
            lines.append("")
        
        lines.append("=" * 70)
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
    
    # ==================== 查询功能 ====================
    
    def list_projects(self) -> List[Dict]:
        """列出所有项目"""
        projects = []
        for name, info in self.metadata["projects"].items():
            stats = info.get("stats", {})
            projects.append({
                "name": name,
                "status": info.get("status"),
                "master_version": info.get("master_version"),
                "spec_count": info.get("spec_count"),
                "file_size_mb": info.get("file_size_mb"),
                "is_large_file": info.get("is_large_file", False),
                "product_models": info.get("product_models", []),
                "product_coverage": stats.get("product_coverage", {}),
                "imported_at": info.get("imported_at")
            })
        return projects
    
    def get_master_versions(self) -> List[Dict]:
        """获取所有母表版本"""
        versions = []
        for ver, info in self.metadata["master"].items():
            versions.append({
                "version": ver,
                "imported_at": info.get("imported_at"),
                "row_count": info.get("row_count"),
                "file_size_mb": info.get("file_size_mb"),
                "is_large_file": info.get("is_large_file", False),
                "current": ver == self.metadata.get("current_master"),
                "description": info.get("description", "")
            })
        return sorted(versions, key=lambda x: x.get("imported_at", ""), reverse=True)
    
    def _add_history(self, action: str, desc: str, data: Dict = None):
        """添加历史记录"""
        self.metadata["history"].append({
            "action": action,
            "description": desc,
            "data": data or {},
            "timestamp": datetime.now().isoformat()
        })
        self.metadata["history"] = self.metadata["history"][-100:]


# ==================== CLI 入口 ====================

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='SpecMaster v4 - 交换机规格验收测试系统（大文件优化版）')
    parser.add_argument('--path', default='.', help='工作目录')
    
    subparsers = parser.add_subparsers(dest='command')
    
    # 导入母表
    cmd_import = subparsers.add_parser('import-master', help='导入规格总表（支持大文件）')
    cmd_import.add_argument('file', help='源文件路径')
    cmd_import.add_argument('--version', help='版本标签')
    cmd_import.add_argument('--desc', help='版本描述')
    
    # 导入项目
    cmd_import_proj = subparsers.add_parser('import-project', help='导入项目规格表（支持大文件）')
    cmd_import_proj.add_argument('name', help='项目名称')
    cmd_import_proj.add_argument('file', help='源文件路径')
    cmd_import_proj.add_argument('--master-version', help='母表版本')
    
    # 校验
    cmd_validate = subparsers.add_parser('validate', help='校验项目规格（流式处理）')
    cmd_validate.add_argument('project', help='项目名称')
    cmd_validate.add_argument('--strict', action='store_true', help='严格模式')
    
    # 列出
    cmd_list = subparsers.add_parser('list', help='列出项目或版本')
    cmd_list.add_argument('--masters', action='store_true', help='列出母表版本')
    
    # 查看项目详情
    cmd_view = subparsers.add_parser('view', help='查看项目详情')
    cmd_view.add_argument('project', help='项目名称')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    master = SpecMasterV4(args.path)
    
    if args.command == 'import-master':
        result = master.import_master(args.file, args.version, args.desc)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    
    elif args.command == 'import-project':
        result = master.import_project(args.name, args.file, args.master_version)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    
    elif args.command == 'validate':
        result = master.validate_project(args.project, args.strict)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    
    elif args.command == 'list':
        if args.masters:
            result = master.get_master_versions()
        else:
            result = master.list_projects()
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    
    elif args.command == 'view':
        if args.project in master.metadata["projects"]:
            result = master.metadata["projects"][args.project]
            print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        else:
            print(json.dumps({"error": f"项目不存在: {args.project}"}))


if __name__ == '__main__':
    main()
