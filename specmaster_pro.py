#!/usr/bin/env python3
"""
SpecMaster Pro - 完整的规格管理及测试系统
整合：规格管理 + 测试管理 + 验收管理
"""

import pandas as pd
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict, Counter
from typing import Dict, List, Optional, Tuple
import hashlib
import re

class SpecMasterPro:
    """规格管理及测试系统 - 专业版"""
    
    def __init__(self, base_path: str = "."):
        self.base_path = Path(base_path)
        self.data_dir = self.base_path / "data"
        self.master_dir = self.data_dir / "master"
        self.projects_dir = self.data_dir / "projects"
        self.test_dir = self.base_path / "test_data"
        self.reports_dir = self.base_path / "reports"
        
        # 创建目录
        for d in [self.data_dir, self.master_dir, self.projects_dir, 
                  self.test_dir, self.reports_dir]:
            d.mkdir(parents=True, exist_ok=True)
        
        # 加载数据
        self.master_df = None
        self.test_cases = {}
        self.test_plans = {}
        self.load_master()
        self.load_test_data()
    
    # ==================== 规格管理 ====================
    
    def load_master(self):
        """加载母表"""
        master_file = self.master_dir / "SRS总表_final.csv"
        if master_file.exists():
            self.master_df = pd.read_csv(master_file, dtype=str)
            print(f"✓ 母表加载完成: {len(self.master_df)} 条规格")
    
    def get_spec_by_srsid(self, srsid: str) -> Optional[Dict]:
        """根据SRSID查询规格"""
        if self.master_df is None:
            return None
        srsid_col = self.master_df.columns[6]
        result = self.master_df[self.master_df[srsid_col] == srsid]
        if len(result) > 0:
            row = result.iloc[0]
            return {col: str(val) if pd.notna(val) else '' 
                   for col, val in zip(self.master_df.columns, row)}
        return None
    
    def search_specs(self, keyword: str, limit: int = 50) -> List[Dict]:
        """搜索规格"""
        if self.master_df is None:
            return []
        
        srsid_col = self.master_df.columns[6]
        feature_col = self.master_df.columns[7]
        
        # 在SRSID和一级特性中搜索
        mask = (
            self.master_df[srsid_col].str.contains(keyword, na=False, case=False) |
            self.master_df[feature_col].str.contains(keyword, na=False, case=False)
        )
        results = self.master_df[mask].head(limit)
        
        return [
            {
                'srsid': row[srsid_col],
                'feature': row[feature_col] if pd.notna(row[feature_col]) else '',
                'project': row[self.master_df.columns[14]] if pd.notna(row[self.master_df.columns[14]]) else '',
                'index': int(idx)
            }
            for idx, row in results.iterrows()
        ]
    
    def get_feature_stats(self) -> Dict:
        """获取功能域统计"""
        if self.master_df is None:
            return {}
        
        feature_col = self.master_df.columns[7]
        test_id_col = self.master_df.columns[33]
        
        stats = []
        for feature, group in self.master_df.groupby(feature_col):
            total = len(group)
            has_test = (group[test_id_col].notna() & 
                       (group[test_id_col] != '') & 
                       (group[test_id_col] != 'ա')).sum()
            
            stats.append({
                'feature': feature,
                'total': total,
                'has_test': int(has_test),
                'no_test': int(total - has_test),
                'test_coverage': round(has_test / total * 100, 2)
            })
        
        return {'features': sorted(stats, key=lambda x: x['total'], reverse=True)}
    
    # ==================== 测试管理 ====================
    
    def load_test_data(self):
        """加载测试数据"""
        test_cases_file = self.test_dir / "test_cases.json"
        test_plans_file = self.test_dir / "test_plans.json"
        
        if test_cases_file.exists():
            with open(test_cases_file, 'r', encoding='utf-8') as f:
                self.test_cases = json.load(f)
        
        if test_plans_file.exists():
            with open(test_plans_file, 'r', encoding='utf-8') as f:
                self.test_plans = json.load(f)
    
    def save_test_data(self):
        """保存测试数据"""
        with open(self.test_dir / "test_cases.json", 'w', encoding='utf-8') as f:
            json.dump(self.test_cases, f, ensure_ascii=False, indent=2)
        
        with open(self.test_dir / "test_plans.json", 'w', encoding='utf-8') as f:
            json.dump(self.test_plans, f, ensure_ascii=False, indent=2)
    
    def create_test_case(self, srsid: str, test_name: str, 
                         test_steps: str, expected_result: str,
                         owner: str = '', priority: str = 'P1') -> Dict:
        """创建测试用例"""
        # 验证SRSID存在
        if not self.get_spec_by_srsid(srsid):
            return {'success': False, 'error': f'SRSID {srsid} 不存在'}
        
        case_id = f"TC_{datetime.now().strftime('%Y%m%d%H%M%S')}_{len(self.test_cases)}"
        
        self.test_cases[case_id] = {
            'id': case_id,
            'srsid': srsid,
            'name': test_name,
            'steps': test_steps,
            'expected': expected_result,
            'owner': owner,
            'priority': priority,
            'status': 'draft',  # draft, ready, executed
            'result': None,  # pass, fail, blocked, na
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'executed_at': None,
            'executor': None
        }
        
        self.save_test_data()
        return {'success': True, 'case_id': case_id}
    
    def create_test_plan(self, name: str, description: str, 
                         srsids: List[str], owner: str = '') -> Dict:
        """创建测试计划"""
        plan_id = f"TP_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # 验证所有SRSID
        invalid_srsids = []
        for srsid in srsids:
            if not self.get_spec_by_srsid(srsid):
                invalid_srsids.append(srsid)
        
        if invalid_srsids:
            return {'success': False, 'error': f'以下SRSID不存在: {invalid_srsids}'}
        
        self.test_plans[plan_id] = {
            'id': plan_id,
            'name': name,
            'description': description,
            'owner': owner,
            'srsids': srsids,
            'status': 'planning',  # planning, in_progress, completed
            'progress': 0,
            'created_at': datetime.now().isoformat(),
            'start_date': None,
            'end_date': None,
            'results': {}  # srsid -> result
        }
        
        self.save_test_data()
        return {'success': True, 'plan_id': plan_id}
    
    def execute_test(self, plan_id: str, srsid: str, 
                     result: str, executor: str, comment: str = '') -> Dict:
        """执行测试"""
        if plan_id not in self.test_plans:
            return {'success': False, 'error': '测试计划不存在'}
        
        plan = self.test_plans[plan_id]
        
        if srsid not in plan['srsids']:
            return {'success': False, 'error': 'SRSID不在测试计划中'}
        
        plan['results'][srsid] = {
            'result': result,  # pass, fail, blocked, na
            'executor': executor,
            'executed_at': datetime.now().isoformat(),
            'comment': comment
        }
        
        # 更新进度
        plan['progress'] = round(len(plan['results']) / len(plan['srsids']) * 100, 2)
        
        # 更新状态
        if plan['progress'] == 100:
            plan['status'] = 'completed'
        elif plan['progress'] > 0:
            plan['status'] = 'in_progress'
        
        self.save_test_data()
        return {'success': True}
    
    def get_test_plan_report(self, plan_id: str) -> Dict:
        """获取测试计划报告"""
        if plan_id not in self.test_plans:
            return {'error': '测试计划不存在'}
        
        plan = self.test_plans[plan_id]
        results = plan['results']
        
        # 统计
        total = len(plan['srsids'])
        executed = len(results)
        passed = sum(1 for r in results.values() if r['result'] == 'pass')
        failed = sum(1 for r in results.values() if r['result'] == 'fail')
        blocked = sum(1 for r in results.values() if r['result'] == 'blocked')
        na = sum(1 for r in results.values() if r['result'] == 'na')
        
        return {
            'plan_id': plan_id,
            'plan_name': plan['name'],
            'total': total,
            'executed': executed,
            'pending': total - executed,
            'pass_rate': round(passed / executed * 100, 2) if executed > 0 else 0,
            'results': {
                'pass': passed,
                'fail': failed,
                'blocked': blocked,
                'na': na
            },
            'progress': plan['progress'],
            'status': plan['status'],
            'owner': plan['owner']
        }
    
    # ==================== 验收管理 ====================
    
    def validate_project_specs(self, project_name: str, 
                                project_srsids: List[str]) -> Dict:
        """验收项目规格"""
        if self.master_df is None:
            return {'error': '母表未加载'}
        
        srsid_col = self.master_df.columns[6]
        master_ids = set(self.master_df[srsid_col].dropna())
        
        # 检查每个SRSID
        validation_results = []
        for srsid in project_srsids:
            if srsid in master_ids:
                spec = self.get_spec_by_srsid(srsid)
                has_test = self._check_has_test(srsid)
                validation_results.append({
                    'srsid': srsid,
                    'exists': True,
                    'has_test': has_test,
                    'status': 'valid'
                })
            else:
                validation_results.append({
                    'srsid': srsid,
                    'exists': False,
                    'has_test': False,
                    'status': 'invalid'
                })
        
        valid_count = sum(1 for r in validation_results if r['status'] == 'valid')
        has_test_count = sum(1 for r in validation_results if r['has_test'])
        
        return {
            'project': project_name,
            'total': len(project_srsids),
            'valid': valid_count,
            'invalid': len(project_srsids) - valid_count,
            'has_test': has_test_count,
            'no_test': valid_count - has_test_count,
            'test_coverage': round(has_test_count / valid_count * 100, 2) if valid_count > 0 else 0,
            'details': validation_results
        }
    
    def _check_has_test(self, srsid: str) -> bool:
        """检查规格是否有测试用例"""
        # 检查母表中的测试脚本ID
        if self.master_df is not None:
            srsid_col = self.master_df.columns[6]
            test_id_col = self.master_df.columns[33]
            
            row = self.master_df[self.master_df[srsid_col] == srsid]
            if len(row) > 0:
                test_id = row[test_id_col].iloc[0]
                if pd.notna(test_id) and test_id != '' and test_id != 'ա':
                    return True
        
        # 检查自定义测试用例
        for case in self.test_cases.values():
            if case['srsid'] == srsid:
                return True
        
        return False
    
    # ==================== 报告生成 ====================
    
    def generate_full_report(self) -> str:
        """生成完整系统报告"""
        lines = [
            "=" * 70,
            "SpecMaster Pro - 系统报告",
            f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 70,
            "",
            "【一、规格总表概况】",
            "-" * 70,
        ]
        
        if self.master_df is not None:
            lines.append(f"  总规格数: {len(self.master_df):,} 条")
            
            # 测试覆盖率
            test_id_col = self.master_df.columns[33]
            has_test = (self.master_df[test_id_col].notna() & 
                       (self.master_df[test_id_col] != '') & 
                       (self.master_df[test_id_col] != 'ա')).sum()
            lines.append(f"  有测试脚本: {has_test:,} 条 ({has_test/len(self.master_df)*100:.2f}%)")
            lines.append(f"  无测试脚本: {len(self.master_df)-has_test:,} 条 ({(len(self.master_df)-has_test)/len(self.master_df)*100:.2f}%)")
        
        lines.extend([
            "",
            "【二、测试管理概况】",
            "-" * 70,
            f"  测试用例数: {len(self.test_cases)} 条",
            f"  测试计划数: {len(self.test_plans)} 个",
        ])
        
        if self.test_plans:
            completed = sum(1 for p in self.test_plans.values() if p['status'] == 'completed')
            in_progress = sum(1 for p in self.test_plans.values() if p['status'] == 'in_progress')
            lines.append(f"  已完成计划: {completed} 个")
            lines.append(f"  进行中计划: {in_progress} 个")
        
        lines.extend([
            "",
            "【三、功能域测试覆盖率 TOP10】",
            "-" * 70,
        ])
        
        feature_stats = self.get_feature_stats()
        for i, f in enumerate(feature_stats.get('features', [])[:10], 1):
            lines.append(f"  {i:2d}. {f['feature'][:30]:30s} {f['test_coverage']:6.2f}% ({f['has_test']}/{f['total']})")
        
        lines.extend([
            "",
            "=" * 70,
        ])
        
        return '\n'.join(lines)


# CLI 入口
def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='SpecMaster Pro - 规格管理及测试系统')
    parser.add_argument('--path', default='.', help='工作目录')
    
    subparsers = parser.add_subparsers(dest='command')
    
    # 搜索规格
    cmd_search = subparsers.add_parser('search', help='搜索规格')
    cmd_search.add_argument('keyword', help='关键词')
    cmd_search.add_argument('--limit', type=int, default=20, help='结果数量')
    
    # 创建测试用例
    cmd_create_case = subparsers.add_parser('create-case', help='创建测试用例')
    cmd_create_case.add_argument('srsid', help='SRSID')
    cmd_create_case.add_argument('name', help='用例名称')
    cmd_create_case.add_argument('--steps', default='', help='测试步骤')
    cmd_create_case.add_argument('--expected', default='', help='期望结果')
    cmd_create_case.add_argument('--owner', default='', help='负责人')
    
    # 创建测试计划
    cmd_create_plan = subparsers.add_parser('create-plan', help='创建测试计划')
    cmd_create_plan.add_argument('name', help='计划名称')
    cmd_create_plan.add_argument('srsids', help='SRSID列表，逗号分隔')
    cmd_create_plan.add_argument('--desc', default='', help='描述')
    cmd_create_plan.add_argument('--owner', default='', help='负责人')
    
    # 执行测试
    cmd_exec = subparsers.add_parser('execute', help='执行测试')
    cmd_exec.add_argument('plan_id', help='计划ID')
    cmd_exec.add_argument('srsid', help='SRSID')
    cmd_exec.add_argument('result', choices=['pass', 'fail', 'blocked', 'na'], help='结果')
    cmd_exec.add_argument('--executor', default='', help='执行人')
    cmd_exec.add_argument('--comment', default='', help='备注')
    
    # 查看报告
    cmd_report = subparsers.add_parser('report', help='查看报告')
    cmd_report.add_argument('plan_id', nargs='?', help='计划ID（可选）')
    
    # 功能域统计
    cmd_feature = subparsers.add_parser('features', help='功能域统计')
    
    # 完整报告
    cmd_full = subparsers.add_parser('full-report', help='完整系统报告')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    system = SpecMasterPro(args.path)
    
    if args.command == 'search':
        results = system.search_specs(args.keyword, args.limit)
        print(f"找到 {len(results)} 条结果：\n")
        for r in results:
            print(f"  SRSID: {r['srsid']}")
            print(f"  特性: {r['feature']}")
            print(f"  项目: {r['project']}")
            print()
    
    elif args.command == 'create-case':
        result = system.create_test_case(
            args.srsid, args.name, args.steps, args.expected, args.owner
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    elif args.command == 'create-plan':
        srsids = [s.strip() for s in args.srsids.split(',')]
        result = system.create_test_plan(args.name, args.desc, srsids, args.owner)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    elif args.command == 'execute':
        result = system.execute_test(args.plan_id, args.srsid, args.result, args.executor, args.comment)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    
    elif args.command == 'report':
        if args.plan_id:
            report = system.get_test_plan_report(args.plan_id)
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print("请指定计划ID")
    
    elif args.command == 'features':
        stats = system.get_feature_stats()
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    
    elif args.command == 'full-report':
        print(system.generate_full_report())


if __name__ == '__main__':
    main()
