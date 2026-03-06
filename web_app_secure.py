#!/usr/bin/env python3
"""
SpecMaster Web - 规格总表管理系统（带登录认证）
技术栈: Flask + 登录认证 + ECharts
"""

from flask import Flask, render_template, jsonify, request, Response, session, redirect, url_for, flash
from functools import wraps
import pandas as pd
import json
import os
import hashlib
from pathlib import Path
from datetime import datetime
from collections import Counter
import threading

app = Flask(__name__)
app.secret_key = 'specmaster_secret_key_2024'  # 用于session加密

# 配置
DATA_DIR = Path("data")
MASTER_CSV = DATA_DIR / "master" / "SRS总表_final.csv"

# 账号密码配置（默认: admin / admin123）
# 密码使用SHA256哈希存储
USERS = {
    'admin': {
        'password_hash': hashlib.sha256('admin123'.encode()).hexdigest(),
        'name': '管理员'
    }
}

# 全局数据缓存
class DataCache:
    def __init__(self):
        self.df = None
        self.stats = {}
        self.lock = threading.Lock()
        self.last_update = None
    
    def load(self):
        with self.lock:
            if MASTER_CSV.exists():
                print(f"[{datetime.now()}] 加载母表数据...")
                self.df = pd.read_csv(MASTER_CSV, dtype=str)
                self._calculate_stats()
                self.last_update = datetime.now()
                print(f"[{datetime.now()}] 加载完成: {len(self.df)} 条记录")
    
    def _calculate_stats(self):
        if self.df is None:
            return
        
        self.stats['total'] = len(self.df)
        self.stats['columns'] = len(self.df.columns)
        
        col_map = {
            'srsid': self.df.columns[6] if len(self.df.columns) > 6 else None,
            'feature': self.df.columns[7] if len(self.df.columns) > 7 else None,
            'project': self.df.columns[14] if len(self.df.columns) > 14 else None,
            'priority': self.df.columns[16] if len(self.df.columns) > 16 else None,
        }
        
        if col_map['feature']:
            feature_counts = self.df[col_map['feature']].value_counts().head(15)
            self.stats['features'] = {
                'labels': feature_counts.index.tolist(),
                'data': feature_counts.values.tolist()
            }
        
        if col_map['project']:
            project_counts = self.df[col_map['project']].value_counts().head(15)
            self.stats['projects'] = {
                'labels': project_counts.index.tolist(),
                'data': project_counts.values.tolist()
            }
        
        quality = {}
        for field, col_idx in [('SRSID', 6), ('一级特性', 7), ('首次项目', 14)]:
            if len(self.df.columns) > col_idx:
                col = self.df.columns[col_idx]
                missing = self.df[col].isna().sum() + (self.df[col] == '').sum()
                quality[field] = {
                    'total': len(self.df),
                    'missing': int(missing),
                    'complete': int(len(self.df) - missing),
                    'rate': round((len(self.df) - missing) / len(self.df) * 100, 2)
                }
        self.stats['quality'] = quality

cache = DataCache()

# 登录验证装饰器
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def verify_password(username, password):
    """验证密码"""
    if username not in USERS:
        return False
    password_hash = hashlib.sha256(password.encode()).hexdigest()
    return USERS[username]['password_hash'] == password_hash

# 路由定义
@app.route('/login', methods=['GET', 'POST'])
def login():
    """登录页面"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if verify_password(username, password):
            session['user'] = username
            session['user_name'] = USERS[username]['name']
            return redirect(url_for('index'))
        else:
            return render_template('login.html', error='账号或密码错误')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    """退出登录"""
    session.pop('user', None)
    session.pop('user_name', None)
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """首页 - 数据看板"""
    return render_template('dashboard.html', user=session.get('user_name', '用户'))

@app.route('/specs')
@login_required
def specs_list():
    """规格列表页"""
    return render_template('specs.html', user=session.get('user_name', '用户'))

@app.route('/api/stats')
@login_required
def api_stats():
    """API: 统计数据"""
    return jsonify({
        'success': True,
        'data': cache.stats,
        'last_update': cache.last_update.isoformat() if cache.last_update else None
    })

@app.route('/api/specs')
@login_required
def api_specs():
    """API: 获取规格列表（分页）"""
    if cache.df is None:
        return jsonify({'success': False, 'error': '数据未加载'})
    
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 50, type=int)
    per_page = min(per_page, 200)
    
    keyword = request.args.get('keyword', '')
    feature_filter = request.args.get('feature', '')
    
    df_filtered = cache.df.copy()
    
    if keyword and len(cache.df.columns) > 6:
        srsid_col = cache.df.columns[6]
        mask = df_filtered[srsid_col].astype(str).str.contains(keyword, na=False, case=False)
        df_filtered = df_filtered[mask]
    
    if feature_filter and len(cache.df.columns) > 7:
        feature_col = cache.df.columns[7]
        df_filtered = df_filtered[df_filtered[feature_col] == feature_filter]
    
    total = len(df_filtered)
    total_pages = (total + per_page - 1) // per_page
    page = max(1, min(page, total_pages))
    
    start = (page - 1) * per_page
    end = start + per_page
    df_page = df_filtered.iloc[start:end]
    
    records = []
    for _, row in df_page.iterrows():
        record = {}
        for i, col in enumerate(cache.df.columns):
            if i in [6, 7, 14, 16]:
                record[f'field_{i}'] = str(row.iloc[i]) if pd.notna(row.iloc[i]) else ''
        record['_index'] = int(row.name)
        records.append(record)
    
    features = []
    if len(cache.df.columns) > 7:
        feature_col = cache.df.columns[7]
        features = cache.df[feature_col].dropna().unique().tolist()[:50]
    
    return jsonify({
        'success': True,
        'data': {
            'records': records,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'total_pages': total_pages
            },
            'filters': {'features': features}
        }
    })

@app.route('/api/spec/<int:index>')
@login_required
def api_spec_detail(index):
    """API: 获取单条规格详情"""
    if cache.df is None or index >= len(cache.df):
        return jsonify({'success': False, 'error': '记录不存在'})
    
    row = cache.df.iloc[index]
    record = {}
    for i, col in enumerate(cache.df.columns):
        record[col] = str(row.iloc[i]) if pd.notna(row.iloc[i]) else ''
    
    return jsonify({'success': True, 'data': record})

@app.route('/api/spec/<int:index>', methods=['PUT'])
@login_required
def api_spec_update(index):
    """API: 更新规格"""
    if cache.df is None or index >= len(cache.df):
        return jsonify({'success': False, 'error': '记录不存在'})
    
    data = request.json
    if not data:
        return jsonify({'success': False, 'error': '无数据'})
    
    with cache.lock:
        for col, value in data.items():
            if col in cache.df.columns:
                cache.df.at[index, col] = value
    
    try:
        cache.df.to_csv(MASTER_CSV, index=False, encoding='utf-8')
        cache._calculate_stats()
        return jsonify({'success': True, 'message': '更新成功'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/spec/<int:index>', methods=['DELETE'])
@login_required
def api_spec_delete(index):
    """API: 删除规格"""
    if cache.df is None or index >= len(cache.df):
        return jsonify({'success': False, 'error': '记录不存在'})
    
    with cache.lock:
        cache.df = cache.df.drop(index).reset_index(drop=True)
    
    try:
        cache.df.to_csv(MASTER_CSV, index=False, encoding='utf-8')
        cache._calculate_stats()
        return jsonify({'success': True, 'message': '删除成功'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/specs', methods=['POST'])
@login_required
def api_spec_create():
    """API: 新增规格"""
    if cache.df is None:
        return jsonify({'success': False, 'error': '数据未加载'})
    
    data = request.json
    if not data:
        return jsonify({'success': False, 'error': '无数据'})
    
    new_row = {}
    for col in cache.df.columns:
        new_row[col] = data.get(col, '')
    
    srsid_col = cache.df.columns[6] if len(cache.df.columns) > 6 else None
    if srsid_col and data.get(srsid_col):
        if data[srsid_col] in cache.df[srsid_col].values:
            return jsonify({'success': False, 'error': 'SRSID已存在'})
    
    with cache.lock:
        new_df = pd.DataFrame([new_row])
        cache.df = pd.concat([cache.df, new_df], ignore_index=True)
    
    try:
        cache.df.to_csv(MASTER_CSV, index=False, encoding='utf-8')
        cache._calculate_stats()
        return jsonify({'success': True, 'message': '创建成功', 'index': len(cache.df) - 1})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/export')
@login_required
def api_export():
    """API: 导出CSV"""
    if cache.df is None:
        return jsonify({'success': False, 'error': '数据未加载'})
    
    csv_data = cache.df.to_csv(index=False, encoding='utf-8-sig')
    
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={
            'Content-Disposition': f'attachment; filename=specs_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        }
    )

if __name__ == '__main__':
    DATA_DIR.mkdir(exist_ok=True)
    (DATA_DIR / "master").mkdir(exist_ok=True)
    
    print("=" * 70)
    print("SpecMaster Web 管理系统（带登录认证）")
    print("=" * 70)
    print(f"数据文件: {MASTER_CSV}")
    print(f"访问地址: http://115.191.60.79")
    print(f"默认账号: admin")
    print(f"默认密码: admin123")
    print("=" * 70)
    
    cache.load()
    
    app.run(host='0.0.0.0', port=8080, debug=False, threaded=True)
