#!/usr/bin/env python3
"""
SpecMaster Pro Web - 完整的规格管理及测试系统 Web版
整合：规格管理 + 测试管理 + 验收管理 + 报告中心
"""

from flask import Flask, render_template, jsonify, request, Response, session, redirect, url_for
from functools import wraps
import pandas as pd
import json
import os
import hashlib
from pathlib import Path
from datetime import datetime
from collections import defaultdict, Counter

app = Flask(__name__)
app.secret_key = 'specmaster_pro_secret_key_2024'

# 配置
BASE_DIR = Path(".")
DATA_DIR = BASE_DIR / "data"
TEST_DIR = BASE_DIR / "test_data"

# 默认账号
USERS = {
    'admin': {
        'password_hash': hashlib.sha256('admin123'.encode()).hexdigest(),
        'name': '管理员'
    }
}

# 全局数据
master_df = None
test_cases = {}
test_plans = {}

def load_data():
    """加载数据"""
    global master_df, test_cases, test_plans
    
    master_file = DATA_DIR / "master" / "SRS总表_final.csv"
    if master_file.exists():
        master_df = pd.read_csv(master_file, dtype=str)
        print(f"✓ 母表加载: {len(master_df)} 条规格")
    
    test_cases_file = TEST_DIR / "test_cases.json"
    if test_cases_file.exists():
        with open(test_cases_file, 'r') as f:
            test_cases = json.load(f)
    
    test_plans_file = TEST_DIR / "test_plans.json"
    if test_plans_file.exists():
        with open(test_plans_file, 'r') as f:
            test_plans = json.load(f)

def save_test_data():
    """保存测试数据"""
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    with open(TEST_DIR / "test_cases.json", 'w') as f:
        json.dump(test_cases, f, ensure_ascii=False, indent=2)
    with open(TEST_DIR / "test_plans.json", 'w') as f:
        json.dump(test_plans, f, ensure_ascii=False, indent=2)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def verify_password(username, password):
    if username not in USERS:
        return False
    return USERS[username]['password_hash'] == hashlib.sha256(password.encode()).hexdigest()

# 路由
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if verify_password(username, password):
            session['user'] = username
            session['user_name'] = USERS[username]['name']
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='账号或密码错误')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def dashboard():
    """仪表盘"""
    stats = {
        'total_specs': len(master_df) if master_df is not None else 0,
        'test_cases': len(test_cases),
        'test_plans': len(test_plans),
        'completed_plans': sum(1 for p in test_plans.values() if p.get('status') == 'completed')
    }
    return render_template('dashboard_pro.html', stats=stats, user=session.get('user_name'))

@app.route('/specs')
@login_required
def specs():
    """规格管理"""
    return render_template('specs_pro.html', user=session.get('user_name'))

@app.route('/test')
@login_required
def test_management():
    """测试管理"""
    return render_template('test_management.html', user=session.get('user_name'))

@app.route('/plans')
@login_required
def test_plans_page():
    """测试计划"""
    return render_template('test_plans.html', user=session.get('user_name'))

@app.route('/reports')
@login_required
def reports():
    """报告中心"""
    return render_template('reports.html', user=session.get('user_name'))

# API 路由
@app.route('/api/stats')
@login_required
def api_stats():
    """获取统计数据"""
    if master_df is None:
        return jsonify({'success': False, 'error': '数据未加载'})
    
    srsid_col = master_df.columns[6]
    test_id_col = master_df.columns[33]
    
    has_test = (master_df[test_id_col].notna() & 
                (master_df[test_id_col] != '') & 
                (master_df[test_id_col] != 'ա')).sum()
    
    return jsonify({
        'success': True,
        'data': {
            'total_specs': len(master_df),
            'test_cases': len(test_cases),
            'test_plans': len(test_plans),
            'has_test_script': int(has_test),
            'no_test_script': int(len(master_df) - has_test),
            'test_coverage': round(has_test / len(master_df) * 100, 2)
        }
    })

@app.route('/api/specs')
@login_required
def api_specs():
    """获取规格列表"""
    if master_df is None:
        return jsonify({'success': False, 'error': '数据未加载'})
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    keyword = request.args.get('keyword', '')
    
    srsid_col = master_df.columns[6]
    feature_col = master_df.columns[7]
    test_id_col = master_df.columns[33]
    
    df_filtered = master_df.copy()
    
    if keyword:
        mask = (
            df_filtered[srsid_col].str.contains(keyword, na=False, case=False) |
            df_filtered[feature_col].str.contains(keyword, na=False, case=False)
        )
        df_filtered = df_filtered[mask]
    
    total = len(df_filtered)
    start = (page - 1) * per_page
    end = start + per_page
    df_page = df_filtered.iloc[start:end]
    
    records = []
    for _, row in df_page.iterrows():
        test_id = row[test_id_col]
        has_test = pd.notna(test_id) and test_id != '' and test_id != 'ա'
        
        records.append({
            'srsid': row[srsid_col],
            'feature': row[feature_col] if pd.notna(row[feature_col]) else '',
            'project': row[master_df.columns[14]] if pd.notna(row[master_df.columns[14]]) else '',
            'has_test': has_test,
            'test_id': str(test_id) if has_test else None
        })
    
    return jsonify({
        'success': True,
        'data': {
            'records': records,
            'total': total,
            'page': page,
            'per_page': per_page
        }
    })

@app.route('/api/test-cases', methods=['GET', 'POST'])
@login_required
def api_test_cases():
    """测试用例管理"""
    global test_cases
    
    if request.method == 'GET':
        return jsonify({
            'success': True,
            'data': list(test_cases.values())
        })
    
    elif request.method == 'POST':
        data = request.json
        srsid = data.get('srsid')
        
        # 验证SRSID
        if master_df is not None:
            srsid_col = master_df.columns[6]
            if srsid not in master_df[srsid_col].values:
                return jsonify({'success': False, 'error': 'SRSID不存在'})
        
        case_id = f"TC_{datetime.now().strftime('%Y%m%d%H%M%S')}_{len(test_cases)}"
        test_cases[case_id] = {
            'id': case_id,
            'srsid': srsid,
            'name': data.get('name'),
            'steps': data.get('steps'),
            'expected': data.get('expected'),
            'owner': data.get('owner', ''),
            'priority': data.get('priority', 'P1'),
            'status': 'ready',
            'result': None,
            'created_at': datetime.now().isoformat()
        }
        save_test_data()
        return jsonify({'success': True, 'case_id': case_id})

@app.route('/api/test-plans', methods=['GET', 'POST'])
@login_required
def api_test_plans():
    """测试计划管理"""
    global test_plans
    
    if request.method == 'GET':
        plans = []
        for plan_id, plan in test_plans.items():
            plans.append({
                'id': plan_id,
                'name': plan['name'],
                'description': plan.get('description', ''),
                'owner': plan.get('owner', ''),
                'status': plan.get('status', 'planning'),
                'progress': plan.get('progress', 0),
                'total': len(plan.get('srsids', [])),
                'executed': len(plan.get('results', {}))
            })
        return jsonify({'success': True, 'data': plans})
    
    elif request.method == 'POST':
        data = request.json
        plan_id = f"TP_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        srsids = data.get('srsids', [])
        
        # 验证所有SRSID
        if master_df is not None:
            srsid_col = master_df.columns[6]
            invalid = [s for s in srsids if s not in master_df[srsid_col].values]
            if invalid:
                return jsonify({'success': False, 'error': f'无效SRSID: {invalid}'})
        
        test_plans[plan_id] = {
            'id': plan_id,
            'name': data.get('name'),
            'description': data.get('description', ''),
            'owner': data.get('owner', ''),
            'srsids': srsids,
            'status': 'planning',
            'progress': 0,
            'results': {},
            'created_at': datetime.now().isoformat()
        }
        save_test_data()
        return jsonify({'success': True, 'plan_id': plan_id})

@app.route('/api/test-plans/<plan_id>/execute', methods=['POST'])
@login_required
def api_execute_test(plan_id):
    """执行测试"""
    if plan_id not in test_plans:
        return jsonify({'success': False, 'error': '测试计划不存在'})
    
    data = request.json
    srsid = data.get('srsid')
    result = data.get('result')
    executor = data.get('executor', session.get('user_name', ''))
    comment = data.get('comment', '')
    
    plan = test_plans[plan_id]
    
    if srsid not in plan['srsids']:
        return jsonify({'success': False, 'error': 'SRSID不在测试计划中'})
    
    plan['results'][srsid] = {
        'result': result,
        'executor': executor,
        'executed_at': datetime.now().isoformat(),
        'comment': comment
    }
    
    # 更新进度
    plan['progress'] = round(len(plan['results']) / len(plan['srsids']) * 100, 2)
    if plan['progress'] == 100:
        plan['status'] = 'completed'
    elif plan['progress'] > 0:
        plan['status'] = 'in_progress'
    
    save_test_data()
    return jsonify({'success': True})

@app.route('/api/test-plans/<plan_id>/report')
@login_required
def api_plan_report(plan_id):
    """获取测试计划报告"""
    if plan_id not in test_plans:
        return jsonify({'success': False, 'error': '测试计划不存在'})
    
    plan = test_plans[plan_id]
    results = plan.get('results', {})
    
    total = len(plan['srsids'])
    executed = len(results)
    passed = sum(1 for r in results.values() if r['result'] == 'pass')
    failed = sum(1 for r in results.values() if r['result'] == 'fail')
    blocked = sum(1 for r in results.values() if r['result'] == 'blocked')
    na = sum(1 for r in results.values() if r['result'] == 'na')
    
    return jsonify({
        'success': True,
        'data': {
            'plan_id': plan_id,
            'plan_name': plan['name'],
            'total': total,
            'executed': executed,
            'pending': total - executed,
            'pass_rate': round(passed / executed * 100, 2) if executed > 0 else 0,
            'results': {'pass': passed, 'fail': failed, 'blocked': blocked, 'na': na},
            'progress': plan.get('progress', 0),
            'status': plan.get('status', 'planning')
        }
    })

if __name__ == '__main__':
    load_data()
    app.run(host='0.0.0.0', port=80, debug=False, threaded=True)
