#!/usr/bin/env python3
"""
SpecMaster v3 - 交换机规格验收测试系统
支持专业线规格总表 + 项目规格表（多型号支持矩阵）
"""

import pandas as pd
import json
import os
import sys
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple
import hashlib
from collections import defaultdict, Counter

class SpecMaster:
    """规格表管理核心类 - v3"""
    
    # 母表关键列（SRS标准格式）
    MASTER_KEY_COLUMNS = {
        'spec_id': ['SRSID', '规格ID', 'SpecID'],
        'spec_code': ['规格编号', 'SpecCode', 'Spec编号'],
        'component': ['组件名', 'Component', '模块'],
        'feature_levels': ['一级特性', '二级特性', '三级特性', '四级特性', '五级特性', '六级特性'],
        'first_project': ['首次支持项目', 'FirstProject', '首项目'],
        'priority': ['优先级', 'Priority', 'Priority'],
        'test_case_id': ['用例ID', 'TestCaseID'],
        'test_case_pkg': ['用例包', 'TestCasePkg'],
        'test_case_name': ['用例名称', 'TestCaseName'],
        'test_steps': ['测试步骤', 'TestSteps'],
        'expected_result': ['期望结果', 'ExpectedResult'],
        'validity': ['规格有效性/自动化性', '有效性'],
    }
    
    # 项目表特有的列模式
    PRODUCT_COLUMN_PATTERNS = [
        r'\([^)]+\)',  # 匹配括号内的型号，如 (JR2C+)S6930-2C
        r'^[A-Z0-9]+[-_][A-Z0-9]',  # 大写字母数字开头的型号格式
    ]
    
    # 支持状态枚举值
    SUPPORT_STATUS = {
        'passed': ['Y_PASS', 'PASS', '通过', 'Y(客户)_PASS', 'Y（客户）_PASS'],
        'failed': ['N_FAIL', 'FAIL', '不通过', '失败'],
        'partial': ['PARTIAL', '部分支持', 'Y_部分'],
        'pending': ['PENDING', '待验证', 'Y_未下发_维护中', '未闭环'],
        'not_supported': ['N/A', '不支持', 'NA'],
    }
    
    def __init__(self, base_path: str = "."):
        self.base_path = Path(base_path)
        self.data_dir = self.base_path / "data"
        self.master_dir = self.data_dir / "master"
        self.projects_dir = self.data_dir / "projects"
        self.reports_dir = self.base_path / "reports"
        
        for d in [self.data_dir, self.master_dir, self.projects_dir, self.reports_dir]:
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
        sha256 = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()[:16]
    
    def _detect_columns(self, df: pd.DataFrame, is_master: bool = True) -> Dict[str, any]:
        """自动识别表格中的关键列"""
        detected = {
            'core': {},
            'product_models': [],
            'project_meta': []
        }
        
        df_cols = list(df.columns)
        df_cols_lower = {str(c).lower(): c for c in df.columns}
        
        # 识别核心列（母表+项目表共有的）
        for key, candidates in self.MASTER_KEY_COLUMNS.items():
            for cand in candidates:
                if cand in df.columns:
                    detected['core'][key] = cand
                    break
                # 模糊匹配
                cand_lower = cand.lower()
                for col_lower, col_orig in df_cols_lower.items():
                    if cand_lower in col_lower or col_lower in cand_lower:
                        detected['core'][key] = col_orig
                        break
        
        # 识别项目表特有的产品型号列
        for col in df_cols:
            col_str = str(col)
            # 匹配型号列模式 (如 (JR2C+)S6930-2C)
            if re.search(r'\([A-Z0-9+]+\)', col_str):
                detected['product_models'].append(col)
            # 也匹配纯型号格式的列
            elif re.match(r'^[A-Z0-9]+[-_][A-Z0-9]', col_str):
                detected['product_models'].append(col)
        
        # 识别项目管理相关列
        project_meta_patterns = ['闭环', '状态', '备注', '进度', '责任人']
        for col in df_cols:
            for pattern in project_meta_patterns:
                if pattern in str(col):
                    detected['project_meta'].append(col)
                    break
        
        return detected
    
    def _read_table(self, filepath: Path) -> pd.DataFrame:
        """读取表格"""
        ext = filepath.suffix.lower()
        
        if ext == '.csv':
            return pd.read_csv(filepath)
        elif ext in ['.xlsx', '.xls']:
            engine = 'xlrd' if ext == '.xls' else None
            return pd.read_excel(filepath, engine=engine)
        else:
            raise ValueError(f"不支持的文件格式: {ext}")
    
    def _parse_support_status(self, value) -> str:
        """解析支持状态"""
        if pd.isna(value) or value == '' or str(value).strip() == '':
            return 'unknown'
        
        val = str(value).strip().upper()
        
        for status, patterns in self.SUPPORT_STATUS.items():
            for pattern in patterns:
                if pattern.upper() in val or val in pattern.upper():
                    return status
        
        # 特殊处理带括号的型号标记
        if val.startswith('Y'):
            return 'passed'
        elif val.startswith('N'):
            return 'not_supported'
        
        return 'unknown'
    
    # ==================== 母表管理 ====================
    
    def import_master(self, source_path: str, version_tag: str = None, 
                      description: str = None) -> Dict:
        """导入规格总表"""
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"源文件不存在: {source_path}")
        
        if not version_tag:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            version_tag = f"v_{timestamp}"
        
        ext = src.suffix
        target_path = self.master_dir / f"master_{version_tag}{ext}"
        
        import shutil
        shutil.copy2(src, target_path)
        
        df = self._read_table(target_path)
        cols = self._detect_columns(df, is_master=True)
        file_hash = self._compute_hash(target_path)
        
        stats = self._analyze_master(df, cols)
        
        self.metadata["master"][version_tag] = {
            "file": str(target_path),
            "hash": file_hash,
            "imported_at": datetime.now().isoformat(),
            "row_count": len(df),
            "columns": list(df.columns),
            "detected_cols": cols,
            "stats": stats,
            "source": str(src),
            "description": description
        }
        self.metadata["current_master"] = version_tag
        
        self._add_history("IMPORT_MASTER", f"导入母表 {version_tag}", {
            "version": version_tag, "rows": len(df)
        })
        
        self._save_metadata()
        
        return {
            "success": True,
            "version": version_tag,
            "rows": len(df),
            "columns": list(df.columns),
            "detected_cols": cols,
            "stats": stats
        }
    
    def _analyze_master(self, df: pd.DataFrame, cols: Dict) -> Dict:
        """分析母表统计信息"""
        stats = {
            "total_specs": len(df),
            "columns_count": len(df.columns),
        }
        
        if 'component' in cols['core']:
            comp_col = cols['core']['component']
            stats["components"] = df[comp_col].value_counts().head(10).to_dict()
        
        if 'priority' in cols['core']:
            pri_col = cols['core']['priority']
            stats["priority_distribution"] = df[pri_col].value_counts().to_dict()
        
        return stats
    
    # ==================== 项目规格表管理 ====================
    
    def import_project(self, project_name: str, source_path: str,
                       master_version: str = None) -> Dict:
        """
        导入项目规格表
        自动识别产品型号列
        """
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"源文件不存在: {source_path}")
        
        if not master_version:
            master_version = self.metadata.get("current_master")
        
        project_dir = self.projects_dir / project_name
        project_dir.mkdir(exist_ok=True)
        
        ext = src.suffix
        target_path = project_dir / f"{project_name}_specs{ext}"
        
        import shutil
        shutil.copy2(src, target_path)
        
        df = self._read_table(target_path)
        cols = self._detect_columns(df, is_master=False)
        
        # 分析项目表特有信息
        project_stats = self._analyze_project(df, cols)
        
        self.metadata["projects"][project_name] = {
            "imported_at": datetime.now().isoformat(),
            "master_version": master_version,
            "file": str(target_path),
            "status": "active",
            "spec_count": len(df),
            "columns": list(df.columns),
            "detected_cols": cols,
            "product_models": cols.get('product_models', []),
            "stats": project_stats
        }
        
        self._add_history("IMPORT_PROJECT", f"导入项目 {project_name}", {
            "project": project_name, 
            "spec_count": len(df),
            "products": cols.get('product_models', [])
        })
        
        self._save_metadata()
        
        return {
            "success": True,
            "project": project_name,
            "spec_count": len(df),
            "product_models": cols.get('product_models', []),
            "file": str(target_path),
            "stats": project_stats
        }
    
    def _analyze_project(self, df: pd.DataFrame, cols: Dict) -> Dict:
        """分析项目表统计信息"""
        stats = {
            "total_specs": len(df),
            "product_coverage": {}
        }
        
        # 统计各型号的支持情况
        for model_col in cols.get('product_models', []):
            model_name = str(model_col)
            status_counts = defaultdict(int)
            
            for val in df[model_col]:
                status = self._parse_support_status(val)
                status_counts[status] += 1
            
            stats["product_coverage"][model_name] = dict(status_counts)
        
        # 闭环状态统计
        if cols.get('project_meta'):
            for meta_col in cols['project_meta']:
                if '闭环' in str(meta_col):
                    stats["closure_status"] = df[meta_col].value_counts().to_dict()
        
        return stats
    
    # ==================== 验收测试核心功能 ====================
    
    def validate_project(self, project_name: str, strict_mode: bool = False) -> Dict:
        """
        项目规格验收测试
        
        Args:
            project_name: 项目名称
            strict_mode: 严格模式（对缺失字段更敏感）
        """
        if project_name not in self.metadata["projects"]:
            raise ValueError(f"项目不存在: {project_name}")
        
        project_info = self.metadata["projects"][project_name]
        master_version = project_info.get("master_version")
        
        if not master_version or master_version not in self.metadata["master"]:
            return {"error": "关联的母表版本不存在"}
        
        # 读取数据
        project_df = self._read_table(Path(project_info["file"]))
        master_info = self.metadata["master"][master_version]
        master_df = self._read_table(Path(master_info["file"]))
        
        proj_cols = project_info.get("detected_cols", {})
        master_cols = master_info.get("detected_cols", {})
        
        errors = []
        warnings = []
        
        # 1. 规格ID存在性检查（母表完整性）
        master_core = master_cols.get('core', master_cols)  # 兼容旧格式
        proj_core = proj_cols.get('core', proj_cols)  # 兼容旧格式
        
        if 'spec_id' in proj_core and 'spec_id' in master_core:
            proj_id_col = proj_cols['core']['spec_id']
            master_id_col = master_cols['core']['spec_id']
            
            if proj_id_col in project_df.columns and master_id_col in master_df.columns:
                project_ids = set(project_df[proj_id_col].dropna())
                master_ids = set(master_df[master_id_col].dropna())
                
                orphan_ids = project_ids - master_ids
                if orphan_ids:
                    errors.append({
                        "type": "ORPHAN_SPEC",
                        "level": "error",
                        "message": f"发现 {len(orphan_ids)} 条母表不存在的规格",
                        "spec_ids": list(orphan_ids)[:10],
                        "suggestion": "这些规格可能是新增规格，需要同步到母表"
                    })
        
        # 2. 规格编号重复检查
        if 'spec_code' in proj_core:
            code_col = proj_core['spec_code']
            if code_col in project_df.columns:
                dupes = project_df[project_df.duplicated(subset=[code_col], keep=False)]
                if len(dupes) > 0:
                    errors.append({
                        "type": "DUPLICATE_SPEC",
                        "level": "error",
                        "message": f"发现 {len(dupes)} 条重复规格编号",
                        "spec_codes": dupes[code_col].unique().tolist()[:10]
                    })
        
        # 3. 产品支持情况完整性检查
        product_models = proj_cols.get('product_models', [])
        for model_col in product_models:
            model_name = str(model_col)
            missing_support = project_df[project_df[model_col].isna() | (project_df[model_col] == '')]
            
            if len(missing_support) > 0:
                warnings.append({
                    "type": "MISSING_SUPPORT_STATUS",
                    "level": "warning",
                    "product": model_name,
                    "message": f"{model_name} 有 {len(missing_support)} 条规格未填写支持状态"
                })
            
            # 检查无效状态值
            invalid_status = []
            for val in project_df[model_col].dropna():
                if self._parse_support_status(val) == 'unknown':
                    invalid_status.append(str(val))
            
            if invalid_status:
                warnings.append({
                    "type": "UNKNOWN_STATUS_VALUE",
                    "level": "warning" if not strict_mode else "error",
                    "product": model_name,
                    "message": f"{model_name} 发现 {len(invalid_status)} 个未识别的状态值",
                    "examples": list(set(invalid_status))[:5]
                })
        
        # 4. 测试用例完整性检查
        if 'test_case_id' in proj_core:
            tc_col = proj_core['test_case_id']
            if tc_col in project_df.columns:
                missing_tc = project_df[project_df[tc_col].isna() | (project_df[tc_col] == '')]
                
                # 筛选出应该有用例的规格（支持/部分支持）
                specs_needing_tc = []
                spec_id_col = proj_core.get('spec_id', 'SRSID')
                for model_col in product_models:
                    for idx, row in missing_tc.iterrows():
                        status = self._parse_support_status(row.get(model_col, ''))
                        if status in ['passed', 'partial']:
                            specs_needing_tc.append(row.get(spec_id_col, idx))
                
                if specs_needing_tc:
                    warnings.append({
                        "type": "MISSING_TESTCASE",
                        "level": "warning",
                        "message": f"发现 {len(set(specs_needing_tc))} 条已支持规格缺少测试用例ID"
                    })
        
        # 5. 闭环状态检查
        if proj_cols.get('project_meta'):
            for meta_col in proj_cols['project_meta']:
                if '闭环' in str(meta_col):
                    unclosed = project_df[~project_df[meta_col].isin(['闭环', '已闭环', 'Closed'])]
                    if len(unclosed) > 0:
                        warnings.append({
                            "type": "UNCLOSED_SPECS",
                            "level": "warning",
                            "message": f"发现 {len(unclosed)} 条规格未闭环",
                            "breakdown": unclosed[meta_col].value_counts().to_dict()
                        })
        
        # 6. 母表覆盖度分析
        coverage = self._calculate_coverage(project_df, master_df, proj_cols, master_cols)
        
        # 生成报告
        report = {
            "project": project_name,
            "validated_at": datetime.now().isoformat(),
            "master_version": master_version,
            "summary": {
                "total_specs": len(project_df),
                "errors": len(errors),
                "warnings": len(warnings),
                "product_models": [str(m) for m in product_models],
                "coverage": coverage
            },
            "errors": errors,
            "warnings": warnings,
            "product_matrix": self._generate_product_matrix(project_df, proj_cols),
            "recommendations": self._generate_recommendations(errors, warnings, coverage)
        }
        
        # 保存报告
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_file = self.reports_dir / f"validation_{project_name}_{timestamp}.json"
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        
        self._generate_text_report(report, report_file.with_suffix('.txt'))
        
        return report
    
    def _calculate_coverage(self, project_df: pd.DataFrame, master_df: pd.DataFrame,
                           proj_cols: Dict, master_cols: Dict) -> Dict:
        """计算项目对母表的覆盖度"""
        coverage = {
            "by_component": {},
            "by_feature": {},
            "overall": {}
        }
        
        master_core = master_cols.get('core', master_cols)
        proj_core = proj_cols.get('core', proj_cols)
        
        if 'spec_id' not in proj_core or 'spec_id' not in master_core:
            return coverage
        
        proj_id_col = proj_core['spec_id']
        master_id_col = master_core['spec_id']
        
        project_ids = set(project_df[proj_id_col].dropna()) if proj_id_col in project_df.columns else set()
        
        # 按组件统计
        if 'component' in master_core:
            comp_col = master_core['component']
            if comp_col in master_df.columns:
                for comp, group in master_df.groupby(comp_col):
                    total = len(group)
                    group_ids = set(group[master_id_col].dropna()) if master_id_col in master_df.columns else set()
                    covered = len(group_ids & project_ids)
                    coverage["by_component"][comp] = {
                        "total": total,
                        "covered": covered,
                        "coverage_rate": round(covered / total * 100, 2) if total > 0 else 0
                    }
        
        # 按一级特性统计
        if 'feature_levels' in master_core and master_core['feature_levels']:
            feat_col = master_core['feature_levels'][0] if isinstance(master_core['feature_levels'], list) else master_core['feature_levels']
            if feat_col in master_df.columns:
                for feat, group in master_df.groupby(feat_col):
                    total = len(group)
                    group_ids = set(group[master_id_col].dropna()) if master_id_col in master_df.columns else set()
                    covered = len(group_ids & project_ids)
                    coverage["by_feature"][str(feat)] = {
                        "total": total,
                        "covered": covered,
                        "coverage_rate": round(covered / total * 100, 2) if total > 0 else 0
                    }
        
        # 总体覆盖
        master_ids = set(master_df[master_id_col].dropna()) if master_id_col in master_df.columns else set()
        coverage["overall"] = {
            "master_total": len(master_df),
            "project_specs": len(project_df),
            "covered_in_master": len(project_ids & master_ids),
            "new_specs": len(project_ids - master_ids)
        }
        
        return coverage
    
    def _generate_product_matrix(self, df: pd.DataFrame, cols: Dict) -> Dict:
        """生成产品支持矩阵统计"""
        matrix = {}
        
        for model_col in cols.get('product_models', []):
            model_name = str(model_col)
            status_dist = defaultdict(int)
            
            for val in df[model_col]:
                status = self._parse_support_status(val)
                status_dist[status] += 1
            
            matrix[model_name] = {
                "passed": status_dist.get('passed', 0),
                "failed": status_dist.get('failed', 0),
                "partial": status_dist.get('partial', 0),
                "pending": status_dist.get('pending', 0),
                "not_supported": status_dist.get('not_supported', 0),
                "unknown": status_dist.get('unknown', 0)
            }
        
        return matrix
    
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
        
        # 覆盖度建议
        low_coverage = []
        for comp, stats in coverage.get("by_component", {}).items():
            if stats["coverage_rate"] < 80 and stats["total"] > 5:
                low_coverage.append(f"{comp}({stats['coverage_rate']}%)")
        
        if low_coverage:
            recommendations.append(f"【注意】以下组件覆盖度较低: {', '.join(low_coverage[:3])}")
        
        return recommendations
    
    def _generate_text_report(self, report: Dict, filepath: Path):
        """生成文本格式的可读报告"""
        lines = [
            "=" * 70,
            f"规格验收测试报告 - {report['project']}",
            f"生成时间: {report['validated_at']}",
            f"母表版本: {report['master_version']}",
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
                "current": ver == self.metadata.get("current_master"),
                "description": info.get("description", "")
            })
        return sorted(versions, key=lambda x: x.get("imported_at", ""), reverse=True)
    
    def get_project_specs(self, project_name: str, filters: Dict = None) -> pd.DataFrame:
        """获取项目规格明细（支持筛选）"""
        if project_name not in self.metadata["projects"]:
            raise ValueError(f"项目不存在: {project_name}")
        
        project_info = self.metadata["projects"][project_name]
        df = self._read_table(Path(project_info["file"]))
        
        if filters:
            for col, value in filters.items():
                if col in df.columns:
                    df = df[df[col] == value]
        
        return df
    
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
    
    parser = argparse.ArgumentParser(description='SpecMaster v3 - 交换机规格验收测试系统')
    parser.add_argument('--path', default='.', help='工作目录')
    
    subparsers = parser.add_subparsers(dest='command')
    
    # 导入母表
    cmd_import = subparsers.add_parser('import-master', help='导入规格总表')
    cmd_import.add_argument('file', help='源文件路径')
    cmd_import.add_argument('--version', help='版本标签')
    cmd_import.add_argument('--desc', help='版本描述')
    
    # 导入项目
    cmd_import_proj = subparsers.add_parser('import-project', help='导入项目规格表')
    cmd_import_proj.add_argument('name', help='项目名称')
    cmd_import_proj.add_argument('file', help='源文件路径')
    cmd_import_proj.add_argument('--master-version', help='母表版本')
    
    # 校验
    cmd_validate = subparsers.add_parser('validate', help='校验项目规格')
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
    
    master = SpecMaster(args.path)
    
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
