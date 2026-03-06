# P0: SDA 线程防挂死告警重复机制 - 探索测试方案

## 测试目标
验证线程挂死后，HAM 的告警触发策略：
1. 告警周期是否严格等于 3 分钟
2. 告警是否有重复抑制机制
3. 告警级别是否会随时间升级
4. 长期挂死是否会产生告警风暴

---

## 预置条件

```bash
# 1. 进入设备 shell
run-system-shell

# 2. 确认 sda 进程和 unit0_thread 存在
ps -eL | grep unit0_thread
# 示例输出：10224 11911 ?  00:04:53 unit0_thread
#         PID   TID

# 3. 记录初始 PID
PID=10224
TID=11911

# 4. 清理历史日志和 bcktrc
clear logging  # 或删除 /var/log/messages 相关条目
rm -f /var/tmp/coredump/bcktrc-unit0_thread-*

# 5. 开启持续日志监控（开一个单独窗口/会话）
tail -f /var/log/messages | grep HA_SELF_CHECK &
```

---

## 测试用例 1: 告警周期精确性验证

### 测试步骤

```bash
# Step 1: 挂起线程
gdb att $TID
# 在 gdb 提示符下按回车，让线程进入阻塞态

# Step 2: 记录挂起时间（设备上执行）
date "+%Y-%m-%d %H:%M:%S.%N" > /tmp/hang_start_time.txt

# Step 3: 持续监控告警，记录每次告警时间
# 方法A: 自动记录
show logging | in HA_SELF_CHECK | append /tmp/alert_log.txt

# 方法B: 手动记录（每分钟检查一次，持续15分钟）
for i in {1..15}; do
    echo "=== Minute $i ===" >> /tmp/alert_log.txt
    date "+%Y-%m-%d %H:%M:%S" >> /tmp/alert_log.txt
    show logging | in HA_SELF_CHECK >> /tmp/alert_log.txt
    sleep 60
done

# Step 4: 15分钟后，恢复线程
# 在 gdb 中执行：
q
y  # 确认 detach

# Step 5: 收集结果
cat /tmp/alert_log.txt
```

### 预期结果分析

```
如果周期严格为3分钟，应看到：
- T+0:00  首次告警
- T+3:00  第二次告警
- T+6:00  第三次告警
- T+9:00  第四次告警
- T+12:00 第五次告警
- T+15:00 第六次告警

允许误差: ±5 秒（考虑系统调度延迟）
```

### 通过标准
- [ ] 告警间隔在 175-185 秒之间
- [ ] 所有告警的线程 TID 一致
- [ ] 所有告警的进程 PID 一致（验证进程未重启）

---

## 测试用例 2: 告警风暴边界测试

### 测试步骤

```bash
# Step 1: 挂起线程
gdb att $TID

# Step 2: 长期挂死（30分钟）
# 在另一个会话中执行监控脚本：
#!/bin/bash
# /tmp/monitor_alert.sh
for i in {1..30}; do
    count=$(show logging | in HA_SELF_CHECK | count)
    echo "Minute $i: Total alerts = $count"
    sleep 60
done

# Step 3: 30分钟后恢复线程
q
y

# Step 4: 统计结果
show logging | in HA_SELF_CHECK
ls -la /var/tmp/coredump/bcktrc-unit0_thread-* | wc -l
```

### 验证点

| 时间 | 预期告警次数 | 预期 bcktrc 文件数 |
|------|-------------|-------------------|
| 3分钟 | 1 | 1 |
| 10分钟 | 3-4 | 3-4 |
| 30分钟 | 10 | 10 |

### 关键问题
```
Q1: 告警是否会无限重复？
Q2: 是否有最大告警次数限制？
Q3: 磁盘空间不足时如何处理？
```

---

## 测试用例 3: 告警抑制机制探测

### 测试步骤

```bash
# Step 1: 挂起线程
gdb att $TID

# Step 2: 观察前5次告警的详细内容
# 每分钟执行：
show logging | in HA_SELF_CHECK

# 重点关注：
# 1. 告警级别是否变化？(%HA-4 是否变成 %HA-3 或 %HA-2)
# 2. 告警内容是否完全相同？
# 3. 是否有"重复告警抑制"或"告警已存在"类日志？

# Step 3: 检查是否有其他相关日志
show logging | in HA_      # 查看所有 HA 相关日志
show logging | in "thread\|hang\|watchdog"  # 模糊匹配

# Step 4: 检查网管告警状态（如果有网管系统）
# 查看网管上该告警是否只显示一条，还是显示多条
```

### 预期结果对比

| 场景 | 有抑制机制 | 无抑制机制 |
|------|-----------|-----------|
| 日志内容 | 首次完整，后续简化为"重复告警" | 每次都完全相同 |
| 告警级别 | 可能逐渐升级 HA-4 → HA-3 → HA-2 | 保持 HA-4 不变 |
| bcktrc | 可能只生成一次 | 每次都有新文件 |
| 网管显示 | 可能只显示一条，计数增加 | 显示多条独立告警 |

---

## 测试用例 4: 告警停止与恢复验证

### 测试步骤

```bash
# Phase 1: 制造告警
# 挂起线程，等待 2 次告警（约 6-7 分钟）
gdb att $TID
# 等待...

# Phase 2: 验证告警正在进行
show logging | in HA_SELF_CHECK
# 应看到 2 条告警

# Phase 3: 恢复线程
# 在 gdb 中：
q
y  # detach

# Phase 4: 记录恢复时间
date "+%Y-%m-%d %H:%M:%S.%N" > /tmp/recover_time.txt

# Phase 5: 持续观察 10 分钟
for i in {1..10}; do
    echo "=== After recovery - Minute $i ==="
    show logging | in HA_SELF_CHECK
    sleep 60
done

# Phase 6: 检查是否有恢复日志
show logging | in "recover\|restore\|resume\|OK"
```

### 预期结果

```
理想情况：
1. 恢复后不再产生新的 HA_SELF_CHECK 告警
2. 可能有类似以下的恢复日志：
   %HA-6-RECOVER: Thread [unit0_thread/11911] has resumed feeding watchdog
   
3. bcktrc 文件不再增加
```

---

## 测试用例 5: 告警与 bcktrc 关联性

### 测试步骤

```bash
# Step 1: 清理历史文件
rm -f /var/tmp/coredump/bcktrc-unit0_thread-*

# Step 2: 挂起线程
gdb att $TID

# Step 3: 等待 N 次告警（如 5 次，约 15 分钟）
sleep 900

# Step 4: 列出所有 bcktrc 文件
ls -la /var/tmp/coredump/bcktrc-unit0_thread-* > /tmp/bcktrc_list.txt

# Step 5: 对比告警次数和文件数量
alert_count=$(show logging | in HA_SELF_CHECK | count)
file_count=$(ls /var/tmp/coredump/bcktrc-unit0_thread-* | wc -l)
echo "Alerts: $alert_count, Files: $file_count"

# Step 6: 分析时间戳对应关系
# 告警时间戳：20200201143917 (Feb 1 14:39:17)
# 文件名：bcktrc-unit0_thread-10224-11911-20200201143917-idx1

# Step 7: 检查文件内容差异
# 比较 idx1 和 idx2 的内容是否相同
diff /var/tmp/coredump/bcktrc-*-idx1 /var/tmp/coredump/bcktrc-*-idx2
```

### 验证点
- 告警次数 == bcktrc 文件数（1:1 关系）
- 文件名时间戳与日志时间戳匹配
- 不同 bcktrc 文件内容是否有差异（调用栈是否变化）

---

## 自动化测试脚本模板

```bash
#!/bin/bash
# sda_watchdog_alert_test.sh

PID=$1
TID=$2
DURATION=${3:-900}  # 默认15分钟
INTERVAL=60

LOG_FILE="/tmp/watchdog_test_$(date +%Y%m%d_%H%M%S).log"

echo "=== SDA Watchdog Alert Test ===" | tee -a $LOG_FILE
echo "PID: $PID, TID: $D, Duration: ${DURATION}s" | tee -a $LOG_FILE
echo "Start time: $(date)" | tee -a $LOG_FILE

# 清理历史
rm -f /var/tmp/coredump/bcktrc-unit0_thread-*

# 挂起线程
echo "Attaching to TID $TID..."
gdb -batch -p $TID -ex "continue" &
GDBPID=$!

# 监控循环
elapsed=0
last_count=0
while [ $elapsed -lt $DURATION ]; do
    sleep $INTERVAL
    elapsed=$((elapsed + INTERVAL))
    
    # 统计告警
    current_count=$(show logging | in HA_SELF_CHECK | count)
    new_alerts=$((current_count - last_count))
    last_count=$current_count
    
    # 统计 bcktrc
    bcktrc_count=$(ls /var/tmp/coredump/bcktrc-* 2>/dev/null | wc -l)
    
    echo "[$(date)] Elapsed: ${elapsed}s, New alerts: $new_alerts, Total: $current_count, Bcktrc: $bcktrc_count" | tee -a $LOG_FILE
done

# 恢复线程
kill $GDBPID 2>/dev/null
echo "Test completed. Detached from thread." | tee -a $LOG_FILE

# 最终统计
echo "=== Final Report ===" | tee -a $LOG_FILE
echo "Total alerts: $last_count" | tee -a $LOG_FILE
echo "Total bcktrc files: $(ls /var/tmp/coredump/bcktrc-* 2>/dev/null | wc -l)" | tee -a $LOG_FILE
echo "End time: $(date)" | tee -a $LOG_FILE
```

---

## 结果记录模板

| 测试项 | 实测结果 | 是否符合预期 | 备注 |
|--------|---------|-------------|------|
| 首次告警时间 | | | |
| 告警周期 | | 3分钟±5秒 | |
| 15分钟告警次数 | | 5-6次 | |
| 告警级别变化 | | 无变化/有升级 | |
| 重复抑制 | | 有/无 | |
| bcktrc 生成 | | 1:1 | |
| 恢复后告警停止 | | 是/否 | |

---

## 风险提示

1. **告警风暴**: 30分钟测试会产生 ~10 条告警，确认网管系统能承受
2. **磁盘空间**: 每个 bcktrc 约 89 字节，长期挂死会累积
3. **业务影响**: unit0_thread 挂死可能影响 sda 业务功能

建议测试前：
- 与网络管理人员确认测试窗口
- 准备快速恢复方案（设备 reload 或 sda 重启）
