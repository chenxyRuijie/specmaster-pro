#!/usr/bin/env python3
"""
生成离线静态 HTML 报告
"""

import pandas as pd
import json
from datetime import datetime
from collections import Counter

csv_path = 'data/master/SRS总表_final.csv'

print("正在生成离线报告...")
df = pd.read_csv(csv_path, dtype=str)

# 统计数据
total = len(df)
feature_col = df.columns[7]
project_col = df.columns[14]

feature_counts = df[feature_col].value_counts().head(15)
project_counts = df[project_col].value_counts().head(15)

# 数据质量
quality = {}
for field, col_idx in [('SRSID', 6), ('一级特性', 7), ('首次项目', 14)]:
    col = df.columns[col_idx]
    missing = df[col].isna().sum() + (df[col] == '').sum()
    quality[field] = {
        'total': len(df),
        'missing': int(missing),
        'complete': int(len(df) - missing),
        'rate': round((len(df) - missing) / len(df) * 100, 2)
    }

# 生成 HTML
html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>SpecMaster - 规格总表分析报告</title>
    <script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
            background: #f5f7fa;
            color: #333;
            line-height: 1.6;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }}
        .header h1 {{ font-size: 28px; margin-bottom: 10px; }}
        .header p {{ opacity: 0.9; }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 30px;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .stat-card {{
            background: white;
            padding: 25px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}
        .stat-card .label {{ color: #666; font-size: 14px; margin-bottom: 8px; }}
        .stat-card .value {{ font-size: 32px; font-weight: 700; color: #667eea; }}
        .chart-container {{
            background: white;
            border-radius: 12px;
            padding: 25px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}
        .chart-container h3 {{
            font-size: 18px;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
        }}
        .chart {{ height: 400px; }}
        .quality-section {{
            background: white;
            border-radius: 12px;
            padding: 25px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}
        .quality-item {{
            display: flex;
            align-items: center;
            margin-bottom: 15px;
            gap: 15px;
        }}
        .quality-item .name {{ width: 100px; font-size: 14px; color: #666; }}
        .quality-item .bar-wrapper {{
            flex: 1;
            height: 20px;
            background: #f0f0f0;
            border-radius: 10px;
            overflow: hidden;
        }}
        .quality-item .bar {{
            height: 100%;
            background: linear-gradient(90deg, #52c41a 0%, #73d13d 100%);
            border-radius: 10px;
        }}
        .quality-item .bar.warning {{
            background: linear-gradient(90deg, #faad14 0%, #ffc53d 100%);
        }}
        .quality-item .bar.error {{
            background: linear-gradient(90deg, #f5222d 0%, #ff4d4f 100%);
        }}
        .quality-item .text {{ width: 100px; text-align: right; font-size: 13px; color: #666; }}
        .footer {{
            text-align: center;
            padding: 30px;
            color: #999;
            font-size: 14px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
        }}
        th, td {{
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
        }}
        th {{
            background: #fafafa;
            font-weight: 600;
            color: #333;
        }}
        tr:hover {{ background: #fafafa; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 SpecMaster - 规格总表分析报告</h1>
        <p>交换机专业线规格总表数据分析 | 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    </div>
    
    <div class="container">
        <div class="stats-grid">
            <div class="stat-card">
                <div class="label">总规格数</div>
                <div class="value">{total:,}</div>
            </div>
            <div class="stat-card">
                <div class="label">功能域数量</div>
                <div class="value">{len(feature_counts)}</div>
            </div>
            <div class="stat-card">
                <div class="label">项目版本数</div>
                <div class="value">{len(project_counts)}</div>
            </div>
            <div class="stat-card">
                <div class="label">数据完整率</div>
                <div class="value">{sum(q['rate'] for q in quality.values())/len(quality):.1f}%</div>
            </div>
        </div>
        
        <div class="chart-container">
            <h3>📊 功能域分布 TOP15</h3>
            <div class="chart" id="featureChart"></div>
        </div>
        
        <div class="chart-container">
            <h3>📈 项目版本分布 TOP15</h3>
            <div class="chart" id="projectChart"></div>
        </div>
        
        <div class="quality-section">
            <h3>✅ 数据质量检查</h3>
            {''.join(f'''
            <div class="quality-item">
                <div class="name">{field}</div>
                <div class="bar-wrapper">
                    <div class="bar {'error' if q['rate'] < 50 else 'warning' if q['rate'] < 90 else ''}" style="width: {q['rate']}%"></div>
                </div>
                <div class="text">{q['complete']:,}/{q['total']:,} ({q['rate']:.1f}%)</div>
            </div>
            ''' for field, q in quality.items())}
        </div>
        
        <div class="chart-container">
            <h3>📋 功能域详细数据</h3>
            <table>
                <tr><th>排名</th><th>功能域</th><th>规格数</th><th>占比</th></tr>
                {''.join(f'<tr><td>{i+1}</td><td>{name}</td><td>{count:,}</td><td>{count/total*100:.1f}%</td></tr>' for i, (name, count) in enumerate(feature_counts.items()))}
            </table>
        </div>
    </div>
    
    <div class="footer">
        <p>SpecMaster Web 管理系统 | 离线报告</p>
    </div>
    
    <script>
        const featureChart = echarts.init(document.getElementById('featureChart'));
        featureChart.setOption({{
            tooltip: {{ trigger: 'axis', axisPointer: {{ type: 'shadow' }} }},
            grid: {{ left: '3%', right: '4%', bottom: '3%', containLabel: true }},
            xAxis: {{ type: 'value' }},
            yAxis: {{
                type: 'category',
                data: {json.dumps(feature_counts.index.tolist()[::-1])},
                axisLabel: {{ fontSize: 11 }}
            }},
            series: [{{
                type: 'bar',
                data: {json.dumps(feature_counts.values.tolist()[::-1])},
                itemStyle: {{
                    color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
                        {{ offset: 0, color: '#83bff6' }},
                        {{ offset: 1, color: '#188df0' }}
                    ])
                }}
            }}]
        }});
        
        const projectChart = echarts.init(document.getElementById('projectChart'));
        projectChart.setOption({{
            tooltip: {{ trigger: 'axis' }},
            grid: {{ left: '3%', right: '4%', bottom: '15%', containLabel: true }},
            xAxis: {{
                type: 'category',
                data: {json.dumps(project_counts.index.tolist())},
                axisLabel: {{ rotate: 45, fontSize: 10 }}
            }},
            yAxis: {{ type: 'value' }},
            series: [{{
                type: 'bar',
                data: {json.dumps(project_counts.values.tolist())},
                itemStyle: {{
                    color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                        {{ offset: 0, color: '#667eea' }},
                        {{ offset: 1, color: '#764ba2' }}
                    ])
                }}
            }}]
        }});
        
        window.addEventListener('resize', () => {{
            featureChart.resize();
            projectChart.resize();
        }});
    </script>
</body>
</html>'''

# 保存报告
output_path = 'reports/规格总表分析报告.html'
with open(output_path, 'w', encoding='utf-8') as f:
    f.write(html_content)

print(f"✓ 离线报告已生成: {output_path}")
print(f"  文件大小: {len(html_content)/1024:.1f} KB")
print()
print("下载后用浏览器直接打开即可查看")
