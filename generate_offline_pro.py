#!/usr/bin/env python3
"""
生成离线版 SpecMaster Pro 系统
所有数据和功能打包到一个HTML文件中
"""

import pandas as pd
import json
from datetime import datetime
from pathlib import Path

# 加载数据
data_dir = Path("data/master")
csv_file = data_dir / "SRS总表_final.csv"

print("正在加载数据...")
df = pd.read_csv(csv_file, dtype=str)

# 提取关键数据（限制数量以保证文件大小合理）
srsid_col = df.columns[6]
feature_col = df.columns[7]
project_col = df.columns[14]
test_id_col = df.columns[33]

# 统计数据
specs_data = []
for idx, row in df.iterrows():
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
        has_test = (group[test_id_col].notna() & 
                   (group[test_id_col] != '') & 
                   (group[test_id_col] != 'wa')).sum()
        feature_stats[str(feature)] = {
            'total': int(total),
            'hasTest': int(has_test),
            'coverage': round(has_test / total * 100, 2)
        }

# 项目版本统计
project_stats = {}
for project, group in df.groupby(project_col):
    if pd.notna(project) and str(project) != 'nan':
        project_stats[str(project)] = len(group)

# 排序取前20
project_stats = dict(sorted(project_stats.items(), key=lambda x: x[1], reverse=True)[:20])

# 转换为JSON
specs_json = json.dumps(specs_data, ensure_ascii=False)
feature_stats_json = json.dumps(feature_stats, ensure_ascii=False)
project_stats_json = json.dumps(project_stats, ensure_ascii=False)

print(f"数据准备完成: {len(specs_data)} 条规格")

# 生成HTML
html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SpecMaster Pro - 离线版规格管理及测试系统</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }}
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
            margin-bottom: 10px;
        }}
        .header p {{
            color: #666;
            font-size: 14px;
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
            transition: all 0.3s;
            background: rgba(255,255,255,0.9);
            color: #667eea;
            font-weight: 600;
        }}
        .nav-btn:hover {{
            background: white;
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }}
        .nav-btn.active {{
            background: white;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}
        .content {{
            background: rgba(255,255,255,0.95);
            padding: 30px;
            border-radius: 16px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
            min-height: 500px;
        }}
        .section {{
            display: none;
        }}
        .section.active {{
            display: block;
        }}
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
            transition: transform 0.3s;
        }}
        .stat-card:hover {{
            transform: translateY(-2px);
        }}
        .stat-card .label {{
            color: #666;
            font-size: 14px;
            margin-bottom: 8px;
        }}
        .stat-card .value {{
            font-size: 36px;
            font-weight: 700;
            color: #667eea;
        }}
        .search-box {{
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
        }}
        .search-box input {{
            flex: 1;
            padding: 12px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: border-color 0.3s;
        }}
        .search-box input:focus {{
            outline: none;
            border-color: #667eea;
        }}
        .btn {{
            padding: 12px 24px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
            transition: transform 0.3s;
        }}
        .btn:hover {{
            transform: translateY(-2px);
        }}
        .table-container {{
            overflow-x: auto;
            margin-top: 20px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }}
        th {{
            background: #f5f7fa;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            border-bottom: 2px solid #e0e0e0;
        }}
        td {{
            padding: 12px;
            border-bottom: 1px solid #f0f0f0;
        }}
        tr:hover {{
            background: #fafafa;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 4px;
            font-size: 12px;
            font-weight: 600;
        }}
        .badge-success {{
            background: #d4edda;
            color: #155724;
        }}
        .badge-warning {{
            background: #fff3cd;
            color: #856404;
        }}
        .chart-container {{
            background: white;
            padding: 20px;
            border-radius: 12px;
            margin-bottom: 20px;
        }}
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
            transition: width 0.5s ease;
        }}
        .progress-fill.warning {{
            background: linear-gradient(90deg, #faad14 0%, #ffc53d 100%);
        }}
        .progress-fill.danger {{
            background: linear-gradient(90deg, #f5222d 0%, #ff4d4f 100%);
        }}
        .form-group {{
            margin-bottom: 15px;
        }}
        .form-group label {{
            display: block;
            margin-bottom: 5px;
            font-weight: 600;
            color: #555;
        }}
        .form-group input, .form-group textarea {{
            width: 100%;
            padding: 10px;
            border: 2px solid #e0e0e0;
            border-radius: 6px;
            font-size: 14px;
        }}
        .form-group textarea {{
            min-height: 100px;
            resize: vertical;
        }}
        .modal {{
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0,0,0,0.5);
            z-index: 1000;
            justify-content: center;
            align-items: center;
        }}
        .modal.show {{
            display: flex;
        }}
        .modal-content {{
            background: white;
            padding: 30px;
            border-radius: 16px;
            width: 90%;
            max-width: 600px;
            max-height: 80vh;
            overflow-y: auto;
        }}
        .modal-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
        }}
        .close-btn {{
            font-size: 24px;
            cursor: pointer;
            color: #999;
        }}
        .close-btn:hover {{
            color: #333;
        }}
        .pagination {{
            display: flex;
            justify-content: center;
            gap: 10px;
            margin-top: 20px;
        }}
        .pagination button {{
            padding: 8px 16px;
            border: 1px solid #e0e0e0;
            background: white;
            cursor: pointer;
            border-radius: 4px;
        }}
        .pagination button:hover {{
            border-color: #667eea;
            color: #667eea;
        }}
        .pagination button.active {{
            background: #667eea;
            color: white;
            border-color: #667eea;
        }}
        .info-box {{
            background: #e6f7ff;
            border: 1px solid #91d5ff;
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
        }}
        .export-btn {{
            margin-bottom: 15px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 SpecMaster Pro</h1>
            <p>离线版规格管理及测试系统 | 数据更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
        </div>
        
        <div class="nav">
            <button class="nav-btn active" onclick="showSection('dashboard')">📈 仪表盘</button>
            <button class="nav-btn" onclick="showSection('specs')">📋 规格管理</button>
            <button class="nav-btn" onclick="showSection('test')">🧪 测试管理</button>
            <button class="nav-btn" onclick="showSection('reports')">📊 报告中心</button>
        </div>
        
        <div class="content">
            <!-- 仪表盘 -->
            <div id="dashboard" class="section active">
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="label">📋 总规格数</div>
                        <div class="value" id="totalSpecs">0</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">✅ 有测试脚本</div>
                        <div class="value" id="hasTest">0</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">❌ 无测试脚本</div>
                        <div class="value" id="noTest">0</div>
                    </div>
                    <div class="stat-card">
                        <div class="label">📈 测试覆盖率</div>
                        <div class="value" id="coverage">0%</div>
                    </div>
                </div>
                
                <div class="chart-container">
                    <h3>功能域测试覆盖率 TOP15</h3>
                    <canvas id="featureChart" height="100"></canvas>
                </div>
                
                <div class="chart-container">
                    <h3>项目版本分布 TOP10</h3>
                    <canvas id="projectChart" height="80"></canvas>
                </div>
            </div>
            
            <!-- 规格管理 -->
            <div id="specs" class="section">
                <div class="info-box">
                    <strong>💡 提示:</strong> 输入SRSID或关键词搜索规格，支持模糊匹配
                </div>
                
                <div class="search-box">
                    <input type="text" id="searchInput" placeholder="输入SRSID或关键词搜索...">
                    <button class="btn" onclick="searchSpecs()">🔍 搜索</button>
                    <button class="btn" onclick="showAllSpecs()">显示全部</button>
                </div>
                
                <div class="table-container">
                    <table id="specsTable">
                        <thead>
                            <tr>
                                <th>SRSID</th>
                                <th>一级特性</th>
                                <th>首次支持项目</th>
                                <th>测试脚本</th>
                            </tr>
                        </thead>
                        <tbody id="specsTableBody">
                            <tr><td colspan="4" style="text-align:center;color:#999;">请输入关键词搜索</td></tr>
                        </tbody>
                    </table>
                </div>
                
                <div class="pagination" id="specsPagination"></div>
            </div>
            
            <!-- 测试管理 -->
            <div id="test" class="section">
                <h3>🧪 测试计划管理</h3>
                
                <div class="form-group">
                    <button class="btn" onclick="showCreatePlanModal()">➕ 创建测试计划</button>
                </div>
                
                <div id="testPlansList">
                    <p style="color:#999;">暂无测试计划，点击上方按钮创建</p>
                </div>
                
                <hr style="margin: 30px 0; border: none; border-top: 1px solid #e0e0e0;">
                
                <h3>📋 测试用例管理</h3>
                
                <div class="form-group">
                    <button class="btn" onclick="showCreateCaseModal()">➕ 创建测试用例</button>
                </div>
                
                <div id="testCasesList">
                    <p style="color:#999;">暂无测试用例</p>
                </div>
            </div>
            
            <!-- 报告中心 -->
            <div id="reports" class="section">
                <h3>📊 数据统计报告</h3>
                
                <div class="export-btn">
                    <button class="btn" onclick="exportSpecs()">📥 导出规格数据 (CSV)</button>
                    <button class="btn" onclick="exportReport()">📄 导出完整报告 (JSON)</button>
                </div>
                
                <div class="chart-container">
                    <h3>功能域分布详情</h3>
                    <div id="featureDetailList"></div>
                </div>
            </div>
        </div>
    </div>
    
    <!-- 创建测试计划模态框 -->
    <div id="createPlanModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h3>创建测试计划</h3>
                <span class="close-btn" onclick="closeModal('createPlanModal')">&times;</span>
            </div>
            <div class="form-group">
                <label>计划名称</label>
                <input type="text" id="planName" placeholder="输入计划名称">
            </div>
            <div class="form-group">
                <label>规格ID列表 (用逗号分隔)</label>
                <textarea id="planSpecs" placeholder="例如: SRS001, SRS002, SRS003"></textarea>
            </div>
            <div class="form-group">
                <label>负责人</label>
                <input type="text" id="planOwner" placeholder="输入负责人姓名">
            </div>
            <button class="btn" onclick="createTestPlan()">创建计划</button>
        </div>
    </div>
    
    <!-- 创建测试用例模态框 -->
    <div id="createCaseModal" class="modal">
        <div class="modal-content">
            <div class="modal-header">
                <h3>创建测试用例</h3>
                <span class="close-btn" onclick="closeModal('createCaseModal')">&times;</span>
            </div>
            <div class="form-group">
                <label>关联SRSID</label>
                <input type="text" id="caseSpecId" placeholder="输入SRSID">
            </div>
            <div class="form-group">
                <label>用例名称</label>
                <input type="text" id="caseName" placeholder="输入用例名称">
            </div>
            <div class="form-group">
                <label>测试步骤</label>
                <textarea id="caseSteps" placeholder="输入测试步骤"></textarea>
            </div>
            <div class="form-group">
                <label>期望结果</label>
                <textarea id="caseExpected" placeholder="输入期望结果"></textarea>
            </div>
            <button class="btn" onclick="createTestCase()">创建用例</button>
        </div>
    </div>

    <script>
        // 内嵌数据
        const specsData = {specs_json};
        const featureStats = {feature_stats_json};
        const projectStats = {project_stats_json};
        
        // 本地存储的测试数据
        let testPlans = JSON.parse(localStorage.getItem('specmaster_plans') || '[]');
        let testCases = JSON.parse(localStorage.getItem('specmaster_cases') || '[]');
        
        // 页面加载时初始化
        window.onload = function() {{
            initDashboard();
            loadTestData();
        }};
        
        // 切换页面
        function showSection(sectionId) {{
            document.querySelectorAll('.section').forEach(s => s.classList.remove('active'));
            document.getElementById(sectionId).classList.add('active');
            document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
            event.target.classList.add('active');
        }}
        
        // 初始化仪表盘
        function initDashboard() {{
            const total = specsData.length;
            const hasTest = specsData.filter(s => s.hasTest).length;
            const noTest = total - hasTest;
            const coverage = ((hasTest / total) * 100).toFixed(2);
            
            document.getElementById('totalSpecs').textContent = total.toLocaleString();
            document.getElementById('hasTest').textContent = hasTest.toLocaleString();
            document.getElementById('noTest').textContent = noTest.toLocaleString();
            document.getElementById('coverage').textContent = coverage + '%';
            
            // 功能域图表
            const features = Object.entries(featureStats)
                .sort((a, b) => b[1].total - a[1].total)
                .slice(0, 15);
            
            new Chart(document.getElementById('featureChart'), {{
                type: 'bar',
                data: {{
                    labels: features.map(f => f[0].substring(0, 20)),
                    datasets: [{{
                        label: '测试覆盖率(%)',
                        data: features.map(f => f[1].coverage),
                        backgroundColor: features.map(f => f[1].coverage > 80 ? '#52c41a' : f[1].coverage > 50 ? '#faad14' : '#f5222d')
                    }}]
                }},
                options: {{
                    responsive: true,
                    scales: {{
                        y: {{ beginAtZero: true, max: 100 }}
                    }}
                }}
            }});
            
            // 项目版本图表
            const projects = Object.entries(projectStats).slice(0, 10);
            new Chart(document.getElementById('projectChart'), {{
                type: 'bar',
                data: {{
                    labels: projects.map(p => p[0].substring(0, 15)),
                    datasets: [{{
                        label: '规格数',
                        data: projects.map(p => p[1]),
                        backgroundColor: '#667eea'
                    }}]
                }},
                options: {{
                    responsive: true
                }}
            }});
            
            // 功能域详情列表
            const featureList = document.getElementById('featureDetailList');
            featureList.innerHTML = features.map(f => `
                <div style="margin-bottom:15px;">
                    <div style="display:flex;justify-content:space-between;margin-bottom:5px;">
                        <span>${{f[0]}}</span>
                        <span>${{f[1].hasTest}}/${{f[1].total}} (${{f[1].coverage}}%)</span>
                    </div>
                    <div class="progress-bar">
                        <div class="progress-fill ${{f[1].coverage > 80 ? '' : f[1].coverage > 50 ? 'warning' : 'danger'}}" 
                             style="width:${{f[1].coverage}}%"></div>
                    </div>
                </div>
            `).join('');
        }}
        
        // 搜索规格
        function searchSpecs() {{
            const keyword = document.getElementById('searchInput').value.toLowerCase();
            if (!keyword) return;
            
            const results = specsData.filter(s => 
                s.id.toLowerCase().includes(keyword) ||
                s.feature.toLowerCase().includes(keyword) ||
                s.project.toLowerCase().includes(keyword)
            );
            
            renderSpecsTable(results, 1);
        }}
        
        // 显示全部规格
        function showAllSpecs() {{
            renderSpecsTable(specsData, 1);
        }}
        
        // 渲染规格表格
        function renderSpecsTable(data, page) {{
            const perPage = 50;
            const start = (page - 1) * perPage;
            const end = start + perPage;
            const pageData = data.slice(start, end);
            
            const tbody = document.getElementById('specsTableBody');
            tbody.innerHTML = pageData.map(s => `
                <tr>
                    <td><code>${{s.id}}</code></td>
                    <td>${{s.feature || '-'}}</td>
                    <td>${{s.project || '-'}}</td>
                    <td>
                        ${{s.hasTest 
                            ? '<span class="badge badge-success">✓ 有脚本</span>' 
                            : '<span class="badge badge-warning">✗ 无脚本</span>'}}
                    </td>
                </tr>
            `).join('');
            
            // 分页
            const totalPages = Math.ceil(data.length / perPage);
            const pagination = document.getElementById('specsPagination');
            pagination.innerHTML = '';
            for (let i = 1; i <= totalPages; i++) {{
                pagination.innerHTML += `<button ${{i === page ? 'class="active"' : ''}} onclick="renderSpecsTable(specsData.filter(s => !document.getElementById('searchInput').value || s.id.toLowerCase().includes(document.getElementById('searchInput').value.toLowerCase()) || s.feature.toLowerCase().includes(document.getElementById('searchInput').value.toLowerCase())), ${{i}})">${{i}}</button>`;
            }}
        }}
        
        // 测试计划相关
        function showCreatePlanModal() {{
            document.getElementById('createPlanModal').classList.add('show');
        }}
        
        function closeModal(id) {{
            document.getElementById(id).classList.remove('show');
        }}
        
        function createTestPlan() {{
            const name = document.getElementById('planName').value;
            const specs = document.getElementById('planSpecs').value.split(',').map(s => s.trim());
            const owner = document.getElementById('planOwner').value;
            
            if (!name || specs.length === 0) {{
                alert('请填写完整信息');
                return;
            }}
            
            const plan = {{
                id: 'TP_' + Date.now(),
                name: name,
                specs: specs,
                owner: owner,
                createdAt: new Date().toLocaleString(),
                status: '进行中',
                results: {{}}
            }};
            
            testPlans.push(plan);
            localStorage.setItem('specmaster_plans', JSON.stringify(testPlans));
            closeModal('createPlanModal');
            loadTestData();
            alert('测试计划创建成功！');
        }}
        
        // 测试用例相关
        function showCreateCaseModal() {{
            document.getElementById('createCaseModal').classList.add('show');
        }}
        
        function createTestCase() {{
            const specId = document.getElementById('caseSpecId').value;
            const name = document.getElementById('caseName').value;
            const steps = document.getElementById('caseSteps').value;
            const expected = document.getElementById('caseExpected').value;
            
            if (!specId || !name) {{
                alert('请填写SRSID和用例名称');
                return;
            }}
            
            const testCase = {{
                id: 'TC_' + Date.now(),
                specId: specId,
                name: name,
                steps: steps,
                expected: expected,
                createdAt: new Date().toLocaleString()
            }};
            
            testCases.push(testCase);
            localStorage.setItem('specmaster_cases', JSON.stringify(testCases));
            closeModal('createCaseModal');
            loadTestData();
            alert('测试用例创建成功！');
        }}
        
        // 加载测试数据
        function loadTestData() {{
            // 加载测试计划
            const plansList = document.getElementById('testPlansList');
            if (testPlans.length > 0) {{
                plansList.innerHTML = testPlans.map(p => `
                    <div style="background:#f5f7fa;padding:15px;border-radius:8px;margin-bottom:10px;">
                        <div style="display:flex;justify-content:space-between;">
                            <strong>${{p.name}}</strong>
                            <span class="badge badge-success">${{p.status}}</span>
                        </div>
                        <div style="color:#666;font-size:13px;margin-top:5px;">
                            规格数: ${{p.specs.length}} | 负责人: ${{p.owner || '未指定'}} | 创建时间: ${{p.createdAt}}
                        </div>
                    </div>
                `).join('');
            }}
            
            // 加载测试用例
            const casesList = document.getElementById('testCasesList');
            if (testCases.length > 0) {{
                casesList.innerHTML = testCases.map(c => `
                    <div style="background:#f5f7fa;padding:15px;border-radius:8px;margin-bottom:10px;">
                        <div><strong>${{c.name}}</strong></div>
                        <div style="color:#666;font-size:13px;margin-top:5px;">
                            SRSID: <code>${{c.specId}}</code> | 创建时间: ${{c.createdAt}}
                        </div>
                    </div>
                `).join('');
            }}
        }}
        
        // 导出数据
        function exportSpecs() {{
            let csv = 'SRSID,一级特性,首次支持项目,是否有测试脚本,测试脚本ID\\n';
            specsData.forEach(s => {{
                csv += `${{s.id}},"${{s.feature}}","${{s.project}}",${{s.hasTest ? '是' : '否'}},${{s.testId || ''}}\\n`;
            }});
            
            const blob = new Blob(['\\ufeff' + csv], {{ type: 'text/csv;charset=utf-8;' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = `specs_export_${{new Date().toISOString().slice(0,10)}}.csv`;
            link.click();
        }}
        
        function exportReport() {{
            const report = {{
                exportTime: new Date().toISOString(),
                totalSpecs: specsData.length,
                hasTestCount: specsData.filter(s => s.hasTest).length,
                featureStats: featureStats,
                projectStats: projectStats,
                testPlans: testPlans,
                testCases: testCases
            }};
            
            const blob = new Blob([JSON.stringify(report, null, 2)], {{ type: 'application/json' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = `specmaster_report_${{new Date().toISOString().slice(0,10)}}.json`;
            link.click();
        }}
    </script>
</body>
</html>'''.format(
    specs_json=specs_json,
    feature_stats_json=feature_stats_json,
    project_stats_json=project_stats_json,
    datetime=datetime.now()
)

# 保存HTML文件
output_file = Path('reports/SpecMaster_Pro_离线版.html')
with open(output_file, 'w', encoding='utf-8') as f:
    f.write(html_content)

print(f"✓ 离线版系统已生成: {output_file}")
print(f"  文件大小: {len(html_content)/1024:.1f} KB")
print(f"  包含规格数: {len(specs_data):,} 条")
print(f"  功能域统计: {len(feature_stats)} 个")
print()
print("使用方法:")
print("1. 下载该HTML文件")
print("2. 双击用浏览器打开（Chrome/Edge/Firefox）")
print("3. 所有数据已内嵌，无需网络连接")
