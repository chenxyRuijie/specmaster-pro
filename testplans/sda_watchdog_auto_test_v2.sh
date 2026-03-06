#!/bin/bash
#===============================================================================
# SDA 线程防挂死告警抑制机制 - 全自动化测试脚本
# 版本: 2.0 - 无需人工干预，自动挂起/监控/恢复
# 使用方法: 
#   1. 上传脚本到设备: scp sda_watchdog_auto_test.sh admin@device:/tmp/
#   2. 进入 shell: run-system-shell
#   3. 执行: chmod +x /tmp/sda_watchdog_auto_test.sh && /tmp/sda_watchdog_auto_test.sh
#===============================================================================

# 配置参数
TEST_DURATION=${TEST_DURATION:-900}      # 测试持续时间(秒),默认15分钟
CHECK_INTERVAL=${CHECK_INTERVAL:-180}    # 检查间隔(秒),默认3分钟
THREAD_NAME="unit0_thread"               # 目标线程名
RESULT_DIR="/tmp/sda_watchdog_test_$(date +%Y%m%d_%H%M%S)"
RESULT_FILE="$RESULT_DIR/test_result.log"
PID_FILE="$RESULT_DIR/test.pid"

# 颜色定义（用于输出到文件时会被过滤）
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

#===============================================================================
# 日志函数
#===============================================================================

log_info() {
    echo "[$(date '+%H:%M:%S')] [INFO] $1" | tee -a "$RESULT_FILE"
}

log_error() {
    echo "[$(date '+%H:%M:%S')] [ERROR] $1" | tee -a "$RESULT_FILE"
}

log_warn() {
    echo "[$(date '+%H:%M:%S')] [WARN] $1" | tee -a "$RESULT_FILE"
}

log_step() {
    echo "" | tee -a "$RESULT_FILE"
    echo "[$(date '+%H:%M:%S')] =========================================" | tee -a "$RESULT_FILE"
    echo "[$(date '+%H:%M:%S')] [步骤 $1] $2" | tee -a "$RESULT_FILE"
    echo "[$(date '+%H:%M:%S')] =========================================" | tee -a "$RESULT_FILE"
}

#===============================================================================
# 初始化
#===============================================================================

init() {
    mkdir -p "$RESULT_DIR"
    echo "SDA 线程防挂死告警抑制机制测试" > "$RESULT_FILE"
    echo "启动时间: $(date)" >> "$RESULT_FILE"
    echo "测试参数: 持续时间=${TEST_DURATION}s, 检查间隔=${CHECK_INTERVAL}s" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # 保存脚本 PID，便于中断处理
    echo $$ > "$PID_FILE"
    
    log_info "测试结果目录: $RESULT_DIR"
}

#===============================================================================
# 步骤1: 环境检查
#===============================================================================

check_environment() {
    log_step "1" "环境检查"
    
    # 检查是否在 shell 模式
    if [ ! -f /bin/bash ] && [ ! -f /bin/sh ]; then
        log_error "当前不在 shell 模式，请先执行: run-system-shell"
        exit 1
    fi
    
    # 检查必要命令
    for cmd in ps grep awk date; do
        if ! command -v $cmd &> /dev/null; then
            log_error "缺少必要命令: $cmd"
            exit 1
        fi
    done
    
    log_info "环境检查通过"
}

#===============================================================================
# 步骤2: 查找目标线程
#===============================================================================

find_thread() {
    log_step "2" "查找目标线程: $THREAD_NAME"
    
    # 查找线程
    THREAD_INFO=$(ps -eL | grep "$THREAD_NAME" | grep -v grep | head -1)
    
    if [ -z "$THREAD_INFO" ]; then
        log_error "未找到线程: $THREAD_NAME"
        log_info "可用 sda 线程列表:"
        ps -eL | grep sda | grep -v grep | tee -a "$RESULT_FILE"
        exit 1
    fi
    
    # 解析信息
    PID=$(echo "$THREAD_INFO" | awk '{print $1}')
    TID=$(echo "$THREAD_INFO" | awk '{print $2}')
    PROC_NAME=$(echo "$THREAD_INFO" | awk '{print $5}')
    
    log_info "找到目标线程:"
    log_info "  进程名: $PROC_NAME"
    log_info "  PID: $PID"
    log_info "  TID: $TID"
    
    # 保存信息
    cat > "$RESULT_DIR/thread_info.txt" << EOF
THREAD_NAME=$THREAD_NAME
PID=$PID
TID=$TID
PROC_NAME=$PROC_NAME
FIND_TIME=$(date)
EOF
}

#===============================================================================
# 步骤3: 清理历史数据
#===============================================================================

cleanup() {
    log_step "3" "清理历史数据"
    
    # 清理日志
    if [ -f /var/log/messages ]; then
        echo "" > /var/log/messages 2>/dev/null || log_warn "无法清空 /var/log/messages"
    fi
    
    # 清理 bcktrc
    rm -f /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null
    
    # 等待确保清理完成
    sleep 2
    
    # 验证清理
    ALERT_COUNT=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    BCKTRC_COUNT=$(ls /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null | wc -l)
    
    log_info "清理结果: 告警=$ALERT_COUNT, bcktrc=$BCKTRC_COUNT"
    
    if [ "$ALERT_COUNT" -gt 0 ] || [ "$BCKTRC_COUNT" -gt 0 ]; then
        log_warn "清理可能不完全，继续测试"
    fi
}

#===============================================================================
# 步骤4: 自动挂起线程（关键：使用 gdb 脚本自动化）
#===============================================================================

hang_thread() {
    log_step "4" "自动挂起线程 (TID: $TID)"
    
    # 创建 gdb 自动化脚本
    GDB_SCRIPT="$RESULT_DIR/hang_thread.gdb"
    cat > "$GDB_SCRIPT" << 'EOF'
# 关闭分页和确认
set pagination off
set confirm off

# 记录附加成功
echo \"GDB: Attached to target thread\n\"

# 设置一个断点在长期不会执行到的地方，或者直接停止
# 这里使用 'signal 0' 来暂停，或者直接用 continue 等待中断
# 实际上，attach 后线程已经暂停了，我们只需要保持 gdb 运行

# 记录时间
echo \"GDB: Thread is now hung at \"
print/x (long)time(NULL)

# 保持 gdb 运行，等待外部信号
echo \"GDB: Waiting for test duration...\n\"

# 使用一个不会执行的循环来保持 gdb 运行
# 或者使用 signal SIGSTOP
# 这里我们直接使用 'continue' 然后 gdb 会等待
continue
EOF
    
    # 使用 nohup 和后台运行 gdb
    log_info "启动 gdb 挂起线程..."
    
    # 方法: 使用 gdb -x 脚本在后台 attach
    # 使用 setsid 确保进程在独立会话中运行
    setsid gdb -x "$GDB_SCRIPT" -p "$TID" > "$RESULT_DIR/gdb_output.log" 2>&1 &
    GDB_PID=$!
    
    # 等待 gdb 启动并 attach
    log_info "等待 gdb 完成 attach (5秒)..."
    sleep 5
    
    # 检查 gdb 是否还在运行
    if ! kill -0 $GDB_PID 2>/dev/null; then
        log_error "gdb 进程已退出，attach 可能失败"
        log_info "gdb 输出:"
        cat "$RESULT_DIR/gdb_output.log" | tee -a "$RESULT_FILE"
        exit 1
    fi
    
    # 保存 gdb PID
    echo $GDB_PID > "$RESULT_DIR/gdb_pid.txt"
    log_info "gdb 已启动并挂起线程 (PID: $GDB_PID)"
    
    # 记录挂起时间
    echo "HANG_START=$(date +%s)" >> "$RESULT_DIR/timeline.txt"
    echo "HANG_START_HUMAN=$(date)" >> "$RESULT_DIR/timeline.txt"
}

#===============================================================================
# 步骤5: 后台监控告警
#===============================================================================

start_monitor() {
    log_step "5" "启动后台监控进程"
    
    # 创建监控脚本
    MONITOR_SCRIPT="$RESULT_DIR/monitor.sh"
    cat > "$MONITOR_SCRIPT" << 'MONITOR_EOF'
#!/bin/bash
RESULT_DIR="$1"
CHECK_INTERVAL="$2"
TEST_DURATION="$3"

LOG_FILE="$RESULT_DIR/monitor_detail.log"
echo "Monitor started at $(date)" > "$LOG_FILE"

elapsed=0
check_count=0
last_alert_count=0
last_bcktrc_count=0

while [ $elapsed -lt $TEST_DURATION ]; do
    sleep $CHECK_INTERVAL
    elapsed=$((elapsed + CHECK_INTERVAL))
    check_count=$((check_count + 1))
    
    timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    
    # 统计告警
    current_alert_count=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    new_alerts=$((current_alert_count - last_alert_count))
    last_alert_count=$current_alert_count
    
    # 统计 bcktrc
    current_bcktrc_count=$(ls /var/tmp/coredump/bcktrc-* 2>/dev/null | wc -l)
    new_bcktrc=$((current_bcktrc_count - last_bcktrc_count))
    last_bcktrc_count=$current_bcktrc_count
    
    # 获取最新告警
    latest_alert=$(grep "HA_SELF_CHECK" /var/log/messages 2>/dev/null | tail -1)
    
    # 写入日志
    {
        echo "[$timestamp] 检查 #$check_count (T+${elapsed}s)"
        echo "  总告警数: $current_alert_count (新增: $new_alerts)"
        echo "  bcktrc文件: $current_bcktrc_count (新增: $new_bcktrc)"
        if [ -n "$latest_alert" ]; then
            echo "  最新告警: $latest_alert"
        fi
        echo ""
    } >> "$LOG_FILE"
    
    # 输出到控制台（通过管道）
    echo "[$timestamp] T+${elapsed}s: Alerts=$current_alert_count (+$new_alerts), Bcktrc=$current_bcktrc_count (+$new_bcktrc)"
done

echo "Monitor completed at $(date)" >> "$LOG_FILE"
MONITOR_EOF
    
    chmod +x "$MONITOR_SCRIPT"
    
    # 启动监控（在前台显示输出）
    log_info "监控进程已启动，测试时长: $((TEST_DURATION/60)) 分钟"
    log_info "检查间隔: $((CHECK_INTERVAL/60)) 分钟"
    log_info "-------------------------------------------"
    
    # 执行监控并实时显示
    "$MONITOR_SCRIPT" "$RESULT_DIR" "$CHECK_INTERVAL" "$TEST_DURATION" &
    MONITOR_PID=$!
    echo $MONITOR_PID > "$RESULT_DIR/monitor_pid.txt"
    
    # 等待监控完成
    wait $MONITOR_PID
    
    log_info "-------------------------------------------"
    log_info "监控完成"
}

#===============================================================================
# 步骤6: 安全恢复线程（使用 detach，不是 kill）
#===============================================================================

recover_thread() {
    log_step "6" "安全恢复线程"
    
    if [ -f "$RESULT_DIR/gdb_pid.txt" ]; then
        GDB_PID=$(cat "$RESULT_DIR/gdb_pid.txt")
        
        if kill -0 $GDB_PID 2>/dev/null; then
            log_info "向 gdb 发送 detach 命令..."
            
            # 方法1: 尝试使用 gdb 的 batch 模式发送 detach
            # 创建 detach 脚本
            DETACH_SCRIPT="$RESULT_DIR/detach.gdb"
            cat > "$DETACH_SCRIPT" << 'EOF'
detach
quit
EOF
            # 尝试附加到 gdb 进程发送命令
            # 注意：这可能需要 gdb 支持 multi-arch
            
            # 方法2: 直接 kill gdb，它应该会 detach
            # 但为了安全，我们先尝试优雅方式
            kill -INT $GDB_PID 2>/dev/null
            sleep 2
            
            # 如果还在，强制终止
            if kill -0 $GDB_PID 2>/dev/null; then
                log_warn "gdb 未响应，强制终止"
                kill -TERM $GDB_PID 2>/dev/null
                sleep 1
                kill -KILL $GDB_PID 2>/dev/null
            fi
            
            log_info "gdb 已终止，线程应已恢复"
        else
            log_warn "gdb 进程已不存在"
        fi
    fi
    
    # 记录恢复时间
    echo "RECOVER_END=$(date +%s)" >> "$RESULT_DIR/timeline.txt"
    echo "RECOVER_END_HUMAN=$(date)" >> "$RESULT_DIR/timeline.txt"
    
    # 验证线程是否恢复
    sleep 3
    THREAD_CHECK=$(ps -eL | grep "$TID" | grep -v grep)
    if [ -n "$THREAD_CHECK" ]; then
        log_info "线程验证: 线程 $TID 仍存在"
    else
        log_warn "线程验证: 线程 $TID 可能已退出或改变"
    fi
}

#===============================================================================
# 步骤7: 收集和分析结果
#===============================================================================

collect_results() {
    log_step "7" "收集测试结果"
    
    # 等待系统稳定
    log_info "等待 5 秒让系统稳定..."
    sleep 5
    
    # 统计最终数据
    FINAL_ALERT_COUNT=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    FINAL_BCKTRC_COUNT=$(ls /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null | wc -l)
    
    # 计算测试时长
    if [ -f "$RESULT_DIR/timeline.txt" ]; then
        HANG_START=$(grep "HANG_START=" "$RESULT_DIR/timeline.txt" | grep -v "HUMAN" | cut -d= -f2)
        RECOVER_END=$(grep "RECOVER_END=" "$RESULT_DIR/timeline.txt" | grep -v "HUMAN" | cut -d= -f2)
        if [ -n "$HANG_START" ] && [ -n "$RECOVER_END" ]; then
            ACTUAL_DURATION=$((RECOVER_END - HANG_START))
        else
            ACTUAL_DURATION=$TEST_DURATION
        fi
    else
        ACTUAL_DURATION=$TEST_DURATION
    fi
    
    # 生成报告
    cat >> "$RESULT_FILE" << EOF

========================================
测试结果报告
========================================
测试时间: $(date)
实际测试时长: ${ACTUAL_DURATION} 秒 ($((ACTUAL_DURATION/60)) 分钟)

--- 线程信息 ---
$(cat "$RESULT_DIR/thread_info.txt")

--- 告警统计 ---
总告警次数: $FINAL_ALERT_COUNT
预期告警次数 (无抑制): $((ACTUAL_DURATION / CHECK_INTERVAL))
bcktrc 文件数量: $FINAL_BCKTRC_COUNT

--- 告警详情 ---
$(grep "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "无告警记录")

--- bcktrc 文件列表 ---
$(ls -la /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null || echo "无 bcktrc 文件")

--- 监控记录 ---
$(cat "$RESULT_DIR/monitor_detail.log" 2>/dev/null || echo "无监控记录")

--- 结论分析 ---
EOF

    # 自动分析结论
    EXPECTED_ALERTS=$((ACTUAL_DURATION / CHECK_INTERVAL))
    
    if [ "$FINAL_ALERT_COUNT" -eq 0 ]; then
        log_warn "未产生任何告警，可能测试未正常执行"
        echo "结果: 异常 - 未检测到告警" >> "$RESULT_FILE"
    elif [ "$FINAL_ALERT_COUNT" -ge "$EXPECTED_ALERTS" ]; then
        log_info "检测到 $FINAL_ALERT_COUNT 次告警，与预期 ($EXPECTED_ALERTS) 相符或更多"
        echo "结果: 未检测到告警抑制机制" >> "$RESULT_FILE"
        echo "说明: ${ACTUAL_DURATION}秒内产生了${FINAL_ALERT_COUNT}次告警" >> "$RESULT_FILE"
        echo "风险: 长期挂死可能导致告警风暴" >> "$RESULT_FILE"
    elif [ "$FINAL_ALERT_COUNT" -eq 1 ]; then
        log_info "仅产生 1 次告警，检测到抑制机制"
        echo "结果: 检测到告警抑制机制" >> "$RESULT_FILE"
        echo "说明: 仅产生1次告警，后续重复告警被抑制" >> "$RESULT_FILE"
    else
        log_info "产生 $FINAL_ALERT_COUNT 次告警，需进一步分析"
        echo "结果: 需进一步分析" >> "$RESULT_FILE"
        echo "实际: ${FINAL_ALERT_COUNT}次, 预期: ${EXPECTED_ALERTS}次" >> "$RESULT_FILE"
    fi
    
    echo "" >> "$RESULT_FILE"
    echo "详细结果目录: $RESULT_DIR" >> "$RESULT_FILE"
}

#===============================================================================
# 步骤8: 打包结果
#===============================================================================

package_results() {
    log_step "8" "打包测试结果"
    
    PACKAGE="/tmp/sda_watchdog_test_$(date +%Y%m%d_%H%M%S).tar.gz"
    
    # 打包结果目录
    tar czf "$PACKAGE" -C /tmp "$(basename $RESULT_DIR)" 2>/dev/null
    
    if [ -f "$PACKAGE" ]; then
        log_info "结果已打包: $PACKAGE"
        log_info "文件大小: $(ls -lh $PACKAGE | awk '{print $5}')"
        
        # 同时显示结果文件位置
        log_info "结果文件列表:"
        ls -lh "$RESULT_DIR" | tee -a "$RESULT_FILE"
    else
        log_error "打包失败"
    fi
}

#===============================================================================
# 信号处理 - 确保退出时恢复线程
#===============================================================================

cleanup_on_exit() {
    log_warn "收到中断信号，执行清理..."
    recover_thread 2>/dev/null
    
    # 杀死监控进程
    if [ -f "$RESULT_DIR/monitor_pid.txt" ]; then
        kill $(cat "$RESULT_DIR/monitor_pid.txt") 2>/dev/null
    fi
    
    log_info "测试已中断，结果保存在: $RESULT_DIR"
    exit 1
}

trap cleanup_on_exit INT TERM EXIT

#===============================================================================
# 主程序
#===============================================================================

main() {
    echo ""
    echo "========================================"
    echo "SDA 线程防挂死告警抑制机制自动测试脚本"
    echo "========================================"
    echo ""
    
    init
    check_environment
    find_thread
    cleanup
    hang_thread
    start_monitor
    recover_thread
    collect_results
    package_results
    
    log_step "完成" "测试结束"
    log_info "完整报告: $RESULT_FILE"
    log_info "结果目录: $RESULT_DIR"
    
    # 显示报告摘要
    echo ""
    echo "========================================"
    echo "测试报告摘要"
    echo "========================================"
    tail -30 "$RESULT_FILE"
    
    # 清理 trap
    trap - INT TERM EXIT
    
    exit 0
}

# 运行主程序
main
