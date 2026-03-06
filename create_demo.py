import pandas as pd
from datetime import datetime

# 创建示例规格总表 (模拟5万条中的样本)
master_data = {
    "规格ID": [f"SPEC_{i:04d}" for i in range(1, 21)],
    "规格名称": [
        "端口镜像", "VLAN tagging", "QoS优先级", "STP生成树", "链路聚合",
        "PoE供电", "SNMP管理", "SSH远程", "ACL访问控制", "IPv6支持",
        "VRRP冗余", "BGP路由", "OSPF协议", "静态路由", "DHCP中继",
        "NTP时间同步", "Syslog日志", "NetFlow流量", "sFlow采样", "LLDP邻居发现"
    ],
    "规格定义": [
        "支持入方向/出方向端口流量镜像", "802.1Q VLAN标记支持", "802.1p QoS优先级标记",
        "生成树协议支持", "LACP链路聚合控制", "以太网供电能力",
        "SNMPv1/v2c/v3管理协议", "SSHv2远程管理", "访问控制列表功能",
        "IPv6地址转发支持", "虚拟路由冗余协议", "边界网关协议",
        "开放最短路径优先", "静态路由配置", "DHCP中继代理",
        "网络时间协议同步", "系统日志记录", "NetFlow流量分析",
        "sFlow采样技术", "链路层发现协议"
    ],
    "所属类别": ["二层功能", "二层功能", "QoS", "二层功能", "二层功能",
                "物理层", "管理", "管理", "安全", "三层功能",
                "高可用", "三层功能", "三层功能", "三层功能", "服务",
                "管理", "管理", "监控", "监控", "二层功能"],
    "版本号": ["1.0"] * 20
}

master_df = pd.DataFrame(master_data)
master_df.to_excel("/root/.openclaw/workspace/data/master/master_v2024.3.xlsx", index=False)
print(f"✓ 创建示例母表: {len(master_df)} 条规格")

# 创建示例项目表 (母表的子集 + 支持情况)
project_data = {
    "规格ID": [f"SPEC_{i:04d}" for i in [1, 2, 3, 5, 6, 7, 8, 9, 10, 15, 16, 17]],
    "规格名称": [
        "端口镜像", "VLAN tagging", "QoS优先级", "链路聚合", "PoE供电",
        "SNMP管理", "SSH远程", "ACL访问控制", "IPv6支持", "DHCP中继",
        "NTP时间同步", "Syslog日志"
    ],
    "支持状态": ["支持", "支持", "支持", "支持", "不支持", "支持", "支持", "部分支持", 
                "支持", "支持", "支持", "支持"],
    "支持型号": [
        "SW-1000, SW-2000", "SW-1000, SW-2000, SW-3000", "SW-2000, SW-3000",
        "SW-2000, SW-3000", "-", "全系列", "全系列", "SW-2000, SW-3000",
        "SW-3000", "SW-2000, SW-3000", "全系列", "全系列"
    ],
    "备注": ["", "", "", "", "硬件限制", "", "", "需要License", 
            "", "", "", ""]
}

project_df = pd.DataFrame(project_data)
project_df.to_excel("/root/.openclaw/workspace/data/projects/Project_X/Project_X_specs.xlsx", index=False)
print(f"✓ 创建示例项目表: {len(project_df)} 条规格")

# 创建元数据
import json
metadata = {
    "master": {
        "v2024.3": {
            "file": "data/master/master_v2024.3.xlsx",
            "imported_at": datetime.now().isoformat(),
            "row_count": 20
        }
    },
    "current_master": "v2024.3",
    "projects": {
        "Project_X": {
            "master_version": "v2024.3",
            "file": "data/projects/Project_X/Project_X_specs.xlsx",
            "status": "active"
        }
    },
    "history": []
}

with open("/root/.openclaw/workspace/data/metadata.json", "w") as f:
    json.dump(metadata, f, indent=2)

print("\n✓ 示例数据已就绪，可以开始测试")
