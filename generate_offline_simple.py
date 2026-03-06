#!/usr/bin/env python3
"""
生成简化版离线 SpecMaster Pro 系统
"""

import pandas as pd
import json
from datetime import datetime
from pathlib import Path

print("正在加载数据...")
df = pd.read_csv('data/master/SRS总表_final.csv', dtype=str)

# 提取关键数据
srsid_col = df.columns[6]
feature_col = df.columns[7]
project_col = df.columns[14]
test_id_col = df.columns[33]

print(f"总规格数: {len(df)}")

# 只取前5000条用于演示（减少文件大小）
sample_df = df.head(5000)

# 准备数据
specs_data = []
for _, row in sample_df.iterrows():
    test_id = row[test_id_col]
    has_test = pd.notna(test_id) and test_id != '' and test_id != 'ա'
    specs_data.append({
        'id': str(row[srsid_col]),
        'feature': str(row[feature_col]) if pd.notna(row[feature_col]) else '',
        'project': str(row[project_col]) if pd.notna(row[project_col]) else '',
        'hasTest': has_test,
        'testId': str(test_id) if has_test else None
    })

# 功能域统计
feature_stats = {}
for feature, group in df.groupby(feature_col):
    if pd.notna(feature):
        total = len(group)
        has_test = (group[test_id_col].notna() & (group[test_id_col] != '') & (group[test_id_col] != 'ա')).sum()
        feature_stats[str(feature)] = {
            'total': int(total),
            'hasTest': int(has_test),
            'coverage': round(has_test / total * 100, 2)
        }

# 转换为JSON字符串
specs_json = json.dumps(specs_data, ensure_ascii=False)
feature_stats_json = json.dumps(feature_stats, ensure_ascii=False)

# 生成简化版HTML（不包含Chart.js，使用纯CSS）
html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SpecMaster Pro - 离线版</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
        }}
        .container {{ max-width: 1400px; margin: 0 auto; padding: 20px; }}
        .header {{
            background: rgba(255,255,255,0.95);
            padding: 30px;
            border-radius: 16px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}
        .header h1 {{
            font-size: 28px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }}
        .nav {{
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }}
        .nav-btn {{
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            background: rgba(255,255,255,0.9);
            color: #667eea;
            font-weight: 600;
        }}
        .nav-btn.active {{ background: white; box-shadow: 0 4px 12px rgba(0,0,0,0.15); }}
        .content {{
            background: rgba(255,255,255,0.95);
            padding: 30px;
            border-radius: 16px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}
        .section {{ display: none; }}
        .section.active {{ display: block; }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .stat-card {{
            background: linear-gradient(135deg, #f5f7fa 0%, #e4e8ec 100%);
            padding: 25px;
            border-radius: 12px;
        }}
        .stat-card .label {{ color: #666; font-size: 14px; margin-bottom: 8px; }}
        .stat-card .value {{ font-size: 36px; font-weight: 700; color: #667eea; }}
        .search-box {{ display: flex; gap: 10px; margin-bottom: 20px; }}
        .search-box input {{
            flex: 1;
            padding: 12px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
        }}
        .btn {{
            padding: 12px 24px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-weight: 600;
        }}
        table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
        th {{ background: #f5f7fa; padding: 12px; text-align: left; font-weight: 600; }}
        td {{ padding: 12px; border-bottom: 1px solid #f0f0f0; }}
        tr:hover {{ background: #fafafa; }}
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}
        .badge-success {{ background: #d4edda; color: #155724; }}
        .badge-warning {{ background: #fff3cd; color: #856404; }}
        .progress-bar {{
            height: 20px;
            background: #f0f0f0;
            border-radius: 10px;
            overflow: hidden;
            margin-top: 8px;
        }}
        .progress-fill {{
            height: 100%;
            background: linear-gradient(90deg, #52c41a 0%, #73d13d 100%);
        }}
        .progress-fill.warning {{ background: linear-gradient(90deg, #faad14 0%, #ffc53d 100%); }}
        .progress-fill.danger {{ background: linear-gradient(90deg, #f5222d 0%, #ff4d4f 100%); }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 SpecMaster Pro 离线版</h1>
            <p style="color:#666;margin-top:10px;">规格管理及测试系统 | 数据时间: {datetime.now().strftime('%Y-%m-%d')}</p>
        </div>
        
        <div class="nav">
            <button class="nav-btn active" onclick="showSection('dashboard')">📈 仪表盘</button>
            <button class="nav-btn" onclick="showSection('specs')">📋 规格查询</button>
            <button class="nav-btn" onclick="showSection('features')">📊 功能域统计</button>
        </div>
        
        <div class="content">
            <!-- 仪表盘 -->
            <div id="dashboard" class="section active">
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="label">📋 演示规格数</div>
                        <div class="value">{len(specs_data):,}</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">✅ 有测试脚本</div>
                        <div class="value" id="hasTestCount">0</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">❌ 无测试脚本</div>
                        <div class="value" id="noTestCount">0</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">📈 覆盖率</div>
                        <div class="value" id="coverageRate">0%</div>
                    </div>
                </div>
                
                <div style="background:white;padding:20px;border-radius:12px;">
                    <h3 style="margin-bottom:15px;">功能域测试覆盖率 TOP10</h3>
                    <div id="featureStats"></div>
                </div>
            </div>
            
            <!-- 规格查询 -->
            <div id="specs" class="section">
                <div class="search-box">
                    <input type="text" id="searchInput" placeholder="输入SRSID或关键词搜索...">
                    <button class="btn" onclick="searchSpecs()">🔍 搜索</button>
                    <button class="btn" onclick="showAllSpecs()">显示全部</button>
                </div>
                <table>
                    <thead>
                        <tr><th>SRSID</th><th>一级特性</th><th>首次项目</th><th>测试脚本</th></tr>
                    </thead>
                    <tbody id="specsTableBody">
                        <tr><td colspan="4" style="text-align:center;color:#999;">请输入关键词搜索</td></tr>
                    </tbody>
                </table>
            </div>
            
            <!-- 功能域统计 -->
            <div id="features" class="section">
                <h3 style="margin-bottom:20px;">功能域测试覆盖率详情</h3>
                <div id="featureDetail"></div>
            </div>
        </div>
    </div>
    
    <script>
        const specsData = {specs_json};
        const featureStats = {feature_stats_json};
        
        function showSection(id) {{
            document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
            document.getElementById(id).classList.add('active');
            document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
            event.target.classList.add('active');
        }}
        
        // 初始化仪表盘
        const hasTest = specsData.filter(s => s.hasTest).length;
        const coverage = ((hasTest / specsData.length) * 100).toFixed(2);
        document.getElementById('hasTestCount').textContent = hasTest.toLocaleString();
        document.getElementById('noTestCount').textContent = (specsData.length - hasTest).toLocaleString();
        document.getElementById('coverageRate').textContent = coverage + '%';
        
        // 功能域统计
        const features = Object.entries(featureStats)
            .sort((a, b) => b[1].total - a[1].total)
            .slice(0, 10);
        
        document.getElementById('featureStats').innerHTML = features.map(f => `
            <div style="margin-bottom:15px;">
                <div style="display:flex;justify-content:space-between;margin-bottom:5px;">
                    <span>${{f[0].substring(0, 30)}}</span>
                    <span>${{f[1].hasTest}}/${{f[1].total}} (${{f[1].coverage}}%)</span>
                </div>
                <div class="progress-bar">
                    <div class="="progress-fill ${{f[1].coverage > 80 ? '' : f[1].coverage > 50 ? 'warning' : 'danger'}}" 
                         style="width:${{f[1].coverage}}%"></div>
                </div>
            </div>
        `).join('');
        
        // 功能域详情
        document.getElementById('featureDetail').innerHTML = features.map(f => `
            <div style="background:#f5f7fa;padding:15px;border-radius:8px;margin-bottom:10px;">
                <strong>${{f[0]}}</strong>
                <div style="color:#666;margin-top:5px;">
                    总规格: ${{f[1].total}} | 有测试: ${{f[1].hasTest}} | 覆盖率: ${{f[1].coverage}}%
                </div>
            </div>
        `).join('');
        
        // 搜索规格
        function searchSpecs() {{
            const keyword = document.getElementById('searchInput').value.toLowerCase();
            if (!keyword) return;
            
            const results = specsData.filter(s => 
                s.id.toLowerCase().includes(keyword) ||
                s.feature.toLowerCase().includes(keyword)
            ).slice(0, 100);
            
            renderSpecs(results);
        }}
        
        function showAllSpecs() {{
            renderSpecs(specsData.slice(0, 200));
        }}
        
        function renderSpecs(data) {{
            document.getElementById('specsTableBody').innerHTML = data.map(s => `
                <tr>
                    <td><code>${{s.id}}</code></td>
                    <td>${{s.feature || '-'}}</td>
                    <td>${{s.project || '-'}}</td>
                    <td>${{s.hasTest ? '<span class="badge badge-success">✓ 有</span>' : '<span class="badge badge-warning">✗ 无</span>'}}</td>
                </tr>
            `).join('');
        }}
    </script>
</body>
</html>'''

with open('reports/SpecMaster_Pro_离线版.html', 'w', encoding='utf-8') as f:
    f.write(html)

print("✓ 离线版系统已生成!")
print("  文件: reports/SpecMaster_Pro_离线版.html")
print(f"  大小: {len(html)/1024:.1f} KB")
print(f"  包含规格: {len(specs_data):,} 条（演示数据）")
print("\n使用方法:")
print("1. 下载该HTML文件")
print("2. 双击用浏览器打开")
print("3. 无需网络，数据已内嵌")
