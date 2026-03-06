# P0-专项: 告警抑制机制探测测试

## 测试目标
验证 HAM 在线程持续挂死场景下，是否存在告警抑制机制，避免告警风暴。

---

## 测试环境准备

### 前置检查清单
```bash
# 1. 进入设备 shell
run-system-shell

# 2. 确认目标线程存在
ps -eL | grep unit0_thread
# 预期输出示例:
# 10224 11911 ?  00:04:53 unit0_thread
#  ↑PID   ↑TID

# 3. 记录关键信息
export PID=10224
export TID=11911
export THREAD_NAME=unit0_thread
export PROC_NAME=xgs.sda.sw

# 4. 清理历史数据
clear logging 2>/dev/null || echo "" > /var/log/messages 2>/dev/null
rm -f /var/tmp/coredump/bcktrc-${THREAD_NAME}-*

# 5. 确认清理成功
show logging | in HA_SELF_CHECK
# 应无输出或输出为空
ls /var/tmp/coredump/bcktrc-* 2>/dev/null
# 应无文件或无关文件
```

---

## 详细测试步骤

### Phase 1: 制造线程挂死（第0分钟）

```bash
# 步骤1.1: 挂起目标线程
gdb att $TID

# 步骤1.2: 在 gdb 提示符下按回车，让线程停在当前位置
# 此时应看到类似输出:
# "Attaching to process 11911"
# "Reading symbols from /sbin/xgs.sda.sw..."

# 步骤1.3: 记录挂死时间
HangStartTime=$(date "+%Y-%m-%d %H:%M:%S")
echo "Thread hung at: $HangStartTime" > /tmp/test_timing.log
```

---

### Phase 2: 采集首次告警（第3分钟）

```bash
# 步骤2.1: 等待首次告警（等待3分钟）
sleep 180

# 步骤2.2: 记录首次告警时间和内容
FirstAlertTime=$(date "+%Y-%m-%d %H:%M:%S")
echo "First alert at: $FirstAlertTime" >> /tmp/test_timing.log

echo "=== FIRST ALERT (T+3min) ===" > /tmp/alert_analysis.log
show logging | in HA_SELF_CHECK >> /tmp/alert_analysis.log

# 步骤2.3: 记录关键信息
echo "First alert details:" >> /tmp/alert_analysis.log
grep "HA_SELF_CHECK" /var/log/messages | tail -1 >> /tmp/alert_analysis.log

# 步骤2.4: 记录 bcktrc 文件
echo "Bcktrc files after first alert:" >> /tmp/alert_analysis.log
ls -la /var/tmp/coredump/bcktrc-${THREAD_NAME}-* >> /tmp/alert_analysis.log 2>&1
```

**预期首次告警格式:**
```
%HA-4-HA_SELF_CHECK: (*1/0) HAM detected that process [xgs.sda.sw/10224] 
                      had encountered hanging in thread [unit0_thread/11911].
```

---

### Phase 3: 采集第二次告警（第6分钟）

```bash
# 步骤3.1: 等待第二次告警
sleep 180

# 步骤3.2: 记录第二次告警
SecondAlertTime=$(date "+%Y-%m-%d %H:%M:%S")
echo "Second alert at: $SecondAlertTime" >> /tmp/test_timing.log

echo "" >> /tmp/alert_analysis.log
echo "=== SECOND ALERT (T+6min) ===" >> /tmp/alert_analysis.log
show logging | in HA_SELF_CHECK >> /tmp/alert_analysis.log

# 步骤3.3: 对比两次告警的差异
echo "" >> /tmp/alert_analysis.log
echo "=== COMPARISON: First vs Second ===" >> /tmp/alert_analysis.log

# 提取最后两条告警
Alerts=$(grep "HA_SELF_CHECK" /var/log/messages | tail -2)
echo "Last 2 alerts:" >> /tmp/alert_analysis.log
echo "$Alerts" >> /tmp/alert_analysis.log

# 检查是否完全相同
echo "" >> /tmp/alert_analysis.log
echo "Are they identical?" >> /tmp/alert_analysis.log
FirstAlert=$(echo "$Alerts" | head -1)
SecondAlert=$(echo "$Alerts" | tail -1)
if [ "$FirstAlert" = "$SecondAlert" ]; then
    echo "YES - Exact same content (NO suppression mechanism)" >> /tmp/alert_analysis.log
else
    echo "NO - Content differs (possible suppression mechanism)" >> /tmp/alert_analysis.log
fi

# 步骤3.4: 检查告警级别
FirstLevel=$(echo "$FirstAlert" | grep -oP '%HA-\K[0-9]+')
SecondLevel=$(echo "$SecondAlert" | grep -oP '%HA-\K[0-9]+')
echo "" >> /tmp/alert_analysis.log
echo "Alert level comparison:" >> /tmp/alert_analysis.log
echo "First alert level: HA-$FirstLevel" >> /tmp/alert_analysis.log
echo "Second alert level: HA-$SecondLevel" >> /tmp/alert_analysis.log
if [ "$FirstLevel" = "$SecondLevel" ]; then
    echo "Level unchanged" >> /tmp/alert_analysis.log
else
    echo "Level CHANGED (First: HA-$FirstLevel, Second: HA-$SecondLevel)" >> /tmp/alert_analysis.log
fi
```

---

### Phase 4: 采集多次告警观察趋势（第9-15分钟）

```bash
# 步骤4.1: 继续等待并采集第3、4、5次告警
for i in 3 4 5; do
    sleep 180
    Minute=$((i * 3))
    echo "" >> /tmp/alert_analysis.log
    echo "=== ALERT #$i (T+${Minute}min) ===" >> /tmp/alert_analysis.log
    
    # 记录当前告警
    CurrentAlert=$(grep "HA_SELF_CHECK" /var/log/messages | tail -1)
    echo "$CurrentAlert" >> /tmp/alert_analysis.log
    
    # 提取告警级别
    CurrentLevel=$(echo "$CurrentAlert" | grep -oP '%HA-\K[0-9]+')
    echo "Alert level: HA-$CurrentLevel" >> /tmp/alert_analysis.log
    
    # 记录时间戳
    echo "Timestamp: $(date '+%Y-%m-%d %H:%M:%S')" >> /tmp/alert_analysis.log
done

# 步骤4.2: 统计15分钟内的总告警数
echo "" >> /tmp/alert_analysis.log
echo "=== 15-MINUTE SUMMARY ===" >> /tmp/alert_analysis.log
TotalAlerts=$(grep -c "HA_SELF_CHECK" /var/log/messages)
echo "Total alerts in 15 minutes: $TotalAlerts" >> /tmp/alert_analysis.log
echo "Expected (no suppression): 5" >> /tmp/alert_analysis.log
echo "Expected (with suppression): 1" >> /tmp/alert_analysis.log

if [ "$TotalAlerts" -eq 5 ]; then
    echo "RESULT: NO suppression mechanism detected" >> /tmp/alert_analysis.log
elif [ "$TotalAlerts" -eq 1 ]; then
    echo "RESULT: Suppression mechanism IS working" >> /tmp/alert_analysis.log
else
    echo "RESULT: Unexpected alert count: $TotalAlerts" >> /tmp/alert_analysis.log
fi

# 步骤4.3: 检查 bcktrc 文件数量
BcktrcCount=$(ls /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null | wc -l)
echo "" >> /tmp/alert_analysis.log
echo "Bcktrc files generated: $BcktrcCount" >> /tmp/alert_analysis.log
```

---

### Phase 5: 恢复线程并观察（第15-20分钟）

```bash
# 步骤5.1: 恢复线程（在 gdb 会话中执行）
# 输入: q
# 输入: y  (确认 detach)
# gdb 输出: "Detaching from program: /sbin/xgs.sda.sw, process 11911"

# 步骤5.2: 记录恢复时间
RecoverTime=$(date "+%Y-%m-%d %H:%M:%S")
echo "" >> /tmp/test_timing.log
echo "Thread recovered at: $RecoverTime" >> /tmp/test_timing.log

# 步骤5.3: 观察恢复后的告警行为（10分钟）
echo "" >> /tmp/alert_analysis.log
echo "=== POST-RECOVERY OBSERVATION (10 min) ===" >> /tmp/alert_analysis.log

AlertCountAfterRecovery=$(grep -c "HA_SELF_CHECK" /var/log/messages)

for i in {1..10}; do
    sleep 60
    CurrentCount=$(grep -c "HA_SELF_CHECK" /var/log/messages)
    NewAlerts=$((CurrentCount - AlertCountAfterRecovery))
    
    echo "Minute $i after recovery: New alerts = $NewAlerts" >> /tmp/alert_analysis.log
    
    if [ $NewAlerts -gt 0 ]; then
        echo "WARNING: Alert generated after recovery!" >> /tmp/alert_analysis.log
        show logging | in HA_SELF_CHECK | tail -1 >> /tmp/alert_analysis.log
    fi
done

# 步骤5.4: 检查是否有恢复日志
echo "" >> /tmp/alert_analysis.log
echo "=== RECOVERY LOG CHECK ===" >> /tmp/alert_analysis.log
show logging | in -i "recover\|restore\|resume\|ok\|normal" | tail -5 >> /tmp/alert_analysis.log
```

---

## 结果判定标准

### 判定1: 告警抑制机制是否存在

| 观察指标 | 无抑制机制 | 有抑制机制 |
|---------|-----------|-----------|
| 15分钟告警次数 | 5 次 | 1 次或逐次减少 |
| 告警内容 | 5 次完全相同 | 后续告警简化或省略 |
| 告警级别 | 始终 %HA-4 | 可能保持不变或升级 |
| bcktrc 文件 | 5 个 | 1 个或逐次减少 |

**判定结论:**
- 如果 15 分钟内产生 **5 条完全相同的告警** → **无告警抑制机制** ⚠️
- 如果 15 分钟内只产生 **1 条告警** → **有告警抑制机制** ✅
- 如果有其他模式 → 需进一步分析

### 判定2: 告警级别升级策略

```
检查告警级别变化:
T+3min:  %HA-4-HA_SELF_CHECK → Level 4 (Warning)
T+6min:  %HA-4-HA_SELF_CHECK → Level 4 (Warning)  
T+9min:  %HA-?-HA_SELF_CHECK → ?
T+12min: %HA-?-HA_SELF_CHECK → ?
T+15min: %HA-?-HA_SELF_CHECK → ?

华为级别定义参考:
- 0: Emergency (紧急)
- 1: Alert     (警报)
- 2: Critical  (严重)
- 3: Error     (错误)
- 4: Warning   (警告)
- 5: Notice    (通知)
- 6: Info      (信息)
- 7: Debug     (调试)
```

**判定结论:**
- 如果始终为 %HA-4 → 无级别升级策略
- 如果级别升高（如 4→3→2）→ 有级别升级策略

### 判定3: 恢复后告警行为

| 观察指标 | 理想行为 | 异常行为 |
|---------|---------|---------|
| 恢复后新告警 | 0 条 | >0 条 |
| 恢复日志 | 有明确恢复日志 | 无恢复日志 |
| bcktrc 生成 | 停止 | 继续生成 |

---

## 测试报告模板

```markdown
# SDA 线程防挂死告警抑制机制测试报告

## 测试基本信息
- 测试设备: [设备型号]
- 软件版本: [RGOS版本]
- 测试时间: [开始时间] - [结束时间]
- 目标线程: unit0_thread (PID: XXX, TID: YYY)

## 测试结果摘要
| 检查项 | 结果 | 说明 |
|--------|------|------|
| 告警抑制机制 | □ 有 / □ 无 | |
| 告警级别升级 | □ 有 / □ 无 | |
| 恢复检测 | □ 正常 / □ 异常 | |

## 详细数据

### 告警时间线
| 序号 | 时间戳 | 告警级别 | 告警内容摘要 |
|------|--------|---------|-------------|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |
| 5 | | | |

### 告警内容对比
**首次告警:**
```
[粘贴完整告警内容]
```

**第二次告警:**
```
[粘贴完整告警内容]
```

**对比结论:** □ 完全相同 / □ 存在差异

### bcktrc 文件统计
- 总文件数: 
- 文件列表:
  - [文件名1]
  - [文件名2]

## 结论与建议

### 发现的问题
1. [问题描述]

### 建议
1. [建议内容]

### 风险评级
□ 高 - 需要立即修复
□ 中 - 需要关注
□ 低 - 可接受
```

---

## 快速验证命令速查

```bash
# 1. 快速查看告警次数
grep -c "HA_SELF_CHECK" /var/log/messages

# 2. 查看最后5条告警
grep "HA_SELF_CHECK" /var/log/messages | tail -5

# 3. 查看告警级别分布
grep "HA_SELF_CHECK" /var/log/messages | grep -oP '%HA-\K[0-9]+' | sort | uniq -c

# 4. 统计 bcktrc 文件
ls /var/tmp/coredump/bcktrc-unit0_thread-* 2>/dev/null | wc -l

# 5. 查看 bcktrc 生成时间
ls -la /var/tmp/coredump/bcktrc-unit0_thread-*

# 6. 一键导出所有测试数据
tar czf /tmp/watchdog_test_$(date +%Y%m%d_%H%M%S).tar.gz \
    /tmp/test_timing.log \
    /tmp/alert_analysis.log \
    /var/log/messages \
    /var/tmp/coredump/bcktrc-unit0_thread-* 2>/dev/null
```
