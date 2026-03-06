#!/bin/bash
#===============================================================================
# SDA 线程防挂死告警抑制机制 - 自动化测试脚本
# 版本: 1.0
# 使用方法: chmod +x sda_watchdog_test.sh && ./sda_watchdog_test.sh
#===============================================================================

# 配置参数
TEST_DURATION=${TEST_DURATION:-900}      # 测试持续时间(秒),默认15分钟
CHECK_INTERVAL=${CHECK_INTERVAL:-180}    # 检查间隔(秒),默认3分钟
THREAD_NAME="unit0_thread"                # 目标线程名
RESULT_DIR="/tmp/sda_watchdog_test_$(date +%Y%m%d_%H%M%S)"
RESULT_FILE="$RESULT_DIR/test_result.log"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

#===============================================================================
# 函数定义
#===============================================================================

print_header() {
    echo -e "${GREEN}========================================${NC}"
    echo -e "${GREEN}  SDA 线程防挂死告警抑制机制测试${NC}"
    echo -e "${GREEN}========================================${NC}"
    echo ""
}

print_step() {
    echo -e "${YELLOW}[步骤 $1]${NC} $2"
}

print_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

# 检查是否在 shell 模式
check_shell_mode() {
    if [ "$SHELL" != "/bin/sh" ] && [ "$SHELL" != "/bin/bash" ]; then
        print_warn "当前可能不在 shell 模式"
        print_info "请先执行: run-system-shell"
        return 1
    fi
    return 0
}

# 查找目标线程
find_target_thread() {
    print_step "1" "查找目标线程: $THREAD_NAME"
    
    THREAD_INFO=$(ps -eL | grep "$THREAD_NAME" | grep -v grep | head -1)
    
    if [ -z "$THREAD_INFO" ]; then
        print_error "未找到线程: $THREAD_NAME"
        print_info "可用线程列表:"
        ps -eL | grep sda | grep -v grep
        return 1
    fi
    
    # 解析 PID 和 TID
    PID=$(echo "$THREAD_INFO" | awk '{print $1}')
    TID=$(echo "$THREAD_INFO" | awk '{print $2}')
    PROC_NAME=$(echo "$THREAD_INFO" | awk '{print $5}')
    
    print_info "找到目标线程:"
    echo "  进程名: $PROC_NAME"
    echo "  PID: $PID"
    echo "  TID: $TID"
    
    # 保存到结果目录
    echo "PID=$PID" > "$RESULT_DIR/thread_info.txt"
    echo "TID=$TID" >> "$RESULT_DIR/thread_info.txt"
    echo "PROC_NAME=$PROC_NAME" >> "$RESULT_DIR/thread_info.txt"
    
    return 0
}

# 清理历史数据
cleanup_history() {
    print_step "2" "清理历史数据"
    
    # 清理日志
    if command -v clear_logging >/dev/null 2>&1; then
        clear_logging 2>/dev/null || true
    else
        echo "" > /var/log/messages 2>/dev/null || true
    fi
    
    # 清理 bcktrc 文件
    rm -f /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null || true
    
    # 清理临时文件
    rm -f /tmp/watchdog_test_*.log 2>/dev/null || true
    
    print_info "清理完成"
}

# 验证清理结果
verify_cleanup() {
    print_step "3" "验证清理结果"
    
    ALERT_COUNT=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    BCKTRC_COUNT=$(ls /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null | wc -l)
    
    if [ "$ALERT_COUNT" -eq 0 ] && [ "$BCKTRC_COUNT" -eq 0 ]; then
        print_info "验证通过，历史数据已清理"
        return 0
    else
        print_warn "清理可能不完全: 告警=$ALERT_COUNT, bcktrc=$BCKTRC_COUNT"
        return 1
    fi
}

# 挂起线程（使用 gdb）
hang_thread() {
    print_step "4" "挂起目标线程 (TID: $TID)"
    print_info "使用 gdb attach 线程，等待 3 秒自动停止..."
    
    # 创建 gdb 脚本
    GDB_SCRIPT="$RESULT_DIR/hang.gdb"
    cat > "$GDB_SCRIPT" << 'EOF'
# 自动停止指令
set pagination off
set confirm off
# 停止在这里
EOF
    
    # 使用 gdb attach 并在后台运行
    # -x 指定脚本，-p 指定进程/线程ID
    gdb -x "$GDB_SCRIPT" -p "$TID" > "$RESULT_DIR/gdb_output.log" 2>&1 &
    GDB_PID=$!
    
    # 保存 gdb PID
    echo $GDB_PID > "$RESULT_DIR/gdb_pid.txt"
    
    print_info "gdb 已启动 (PID: $GDB_PID)"
    print_info "等待 5 秒确保线程已挂起..."
    sleep 5
    
    # 检查 gdb 是否还在运行
    if kill -0 $GDB_PID 2>/dev/null; then
        print_info "线程挂起成功"
        return 0
    else
        print_error "gdb 进程已退出，可能挂起失败"
        cat "$RESULT_DIR/gdb_output.log"
        return 1
    fi
}

# 监控告警（后台进程）
monitor_alerts() {
    print_step "5" "启动监控进程"
    
    MONITOR_SCRIPT="$RESULT_DIR/monitor.sh"
    cat > "$MONITOR_SCRIPT" << 'EOF'
#!/bin/bash
RESULT_DIR="$1"
CHECK_INTERVAL="$2"
TEST_DURATION="$3"

elapsed=0
check_count=0
last_alert_count=0

while [ $elapsed -lt $TEST_DURATION ]; do
    sleep $CHECK_INTERVAL
    elapsed=$((elapsed + CHECK_INTERVAL))
    check_count=$((check_count + 1))
    
    # 记录时间戳
    timestamp=$(date "+%Y-%m-%d %H:%M:%S")
    
    # 统计告警
    current_alert_count=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    new_alerts=$((current_alert_count - last_alert_count))
    last_alert_count=$current_alert_count
    
    # 统计 bcktrc
    bcktrc_count=$(ls /var/tmp/coredump/bcktrc-* 2>/dev/null | wc -l)
    
    # 获取最新告警内容
    latest_alert=$(grep "HA_SELF_CHECK" /var/log/messages 2>/dev/null | tail -1)
    
    # 写入结果
    echo "[$timestamp] Check #$check_count (T+${elapsed}s):" >> "$RESULT_DIR/monitor.log"
    echo "  Total alerts: $current_alert_count (+$new_alerts new)" >> "$RESULT_DIR/monitor.log"
    echo "  Bcktrc files: $bcktrc_count" >> "$RESULT_DIR/monitor.log"
    echo "  Latest alert: $latest_alert" >> "$RESULT_DIR/monitor.log"
    echo "" >> "$RESULT_DIR/monitor.log"
    
    # 同时输出到控制台
    echo "[$timestamp] T+${elapsed}s: Alerts=$current_alert_count (+$new_alerts), Bcktrc=$bcktrc_count"
done
EOF
    chmod +x "$MONITOR_SCRIPT"
    
    # 启动监控
    "$MONITOR_SCRIPT" "$RESULT_DIR" "$CHECK_INTERVAL" "$TEST_DURATION" &
    MONITOR_PID=$!
    echo $MONITOR_PID > "$RESULT_DIR/monitor_pid.txt"
    
    print_info "监控进程已启动 (PID: $MONITOR_PID)"
    print_info "测试将持续 $TEST_DURATION 秒 ($((TEST_DURATION/60)) 分钟)"
    print_info "每 $CHECK_INTERVAL 秒检查一次"
}

# 等待测试完成
wait_for_test() {
    print_step "6" "等待测试完成..."
    print_info "开始时间: $(date)"
    print_info "预计结束: $(date -d "+$TEST_DURATION seconds" 2>/dev/null || echo "请等待 $((TEST_DURATION/60)) 分钟")"
    echo ""
    
    # 显示进度
    elapsed=0
    while [ $elapsed -lt $TEST_DURATION ]; do
        sleep 60
        elapsed=$((elapsed + 60))
        remaining=$((TEST_DURATION - elapsed))
        percent=$((elapsed * 100 / TEST_DURATION))
        
        printf "\r进度: [%d/%d 分钟] %d%% 完成, 剩余 %d 分钟" \
            $((elapsed/60)) $((TEST_DURATION/60)) $percent $((remaining/60))
    done
    
    echo ""
    echo ""
    print_info "测试等待期结束"
}

# 恢复线程
recover_thread() {
    print_step "7" "恢复线程"
    
    # 读取 gdb PID
    if [ -f "$RESULT_DIR/gdb_pid.txt" ]; then
        GDB_PID=$(cat "$RESULT_DIR/gdb_pid.txt")
        
        if kill -0 $GDB_PID 2>/dev/null; then
            print_info "停止 gdb 进程 (PID: $GDB_PID)..."
            kill -TERM $GDB_PID 2>/dev/null
            sleep 2
            
            # 确保已停止
            if kill -0 $GDB_PID 2>/dev/null; then
                kill -KILL $GDB_PID 2>/dev/null
            fi
            
            print_info "线程已恢复"
        else
            print_warn "gdb 进程已不存在"
        fi
    fi
    
    # 记录恢复时间
    echo "Recovery time: $(date)" >> "$RESULT_DIR/test_timeline.txt"
}

# 等待监控完成
wait_monitor() {
    print_step "8" "等待监控进程完成"
    
    if [ -f "$RESULT_DIR/monitor_pid.txt" ]; then
        MONITOR_PID=$(cat "$RESULT_DIR/monitor_pid.txt")
        
        # 等待最多 30 秒
        wait_count=0
        while kill -0 $MONITOR_PID 2>/dev/null && [ $wait_count -lt 30 ]; do
            sleep 1
            wait_count=$((wait_count + 1))
        done
        
        if kill -0 $MONITOR_PID 2>/dev/null; then
            kill -TERM $MONITOR_PID 2>/dev/null
        fi
    fi
    
    print_info "监控完成"
}

# 收集最终结果
collect_results() {
    print_step "9" "收集测试结果"
    
    echo "" >> "$RESULT_FILE"
    echo "========================================" >> "$RESULT_FILE"
    echo "SDA 线程防挂死告警抑制机制测试报告" >> "$RESULT_FILE"
    echo "========================================" >> "$RESULT_FILE"
    echo "测试时间: $(date)" >> "$RESULT_FILE"
    echo "设备信息: $(show version | head -3)" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # 线程信息
    echo "--- 线程信息 ---" >> "$RESULT_FILE"
    cat "$RESULT_DIR/thread_info.txt" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # 告警统计
    echo "--- 告警统计 ---" >> "$RESULT_FILE"
    TOTAL_ALERTS=$(grep -c "HA_SELF_CHECK" /var/log/messages 2>/dev/null || echo "0")
    echo "总告警次数: $TOTAL_ALERTS" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # 告警详情
    echo "--- 告警详情 ---" >> "$RESULT_FILE"
    grep "HA_SELF_CHECK" /var/log/messages >> "$RESULT_FILE" 2>/dev/null || echo "无告警记录" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # bcktrc 统计
    echo "--- bcktrc 文件统计 ---" >> "$RESULT_FILE"
    BCKTRC_COUNT=$(ls /var/tmp/coredump/bcktrc-${THREAD_NAME}-* 2>/dev/null | wc -l)
    echo "bcktrc 文件数量: $BCKTRC_COUNT" >> "$RESULT_FILE"
    ls -la /var/tmp/coredump/bcktrc-${THREAD_NAME}-* >> "$RESULT_FILE" 2>/dev/null || echo "无 bcktrc 文件" >> "$RESULT_FILE"
    echo "" >> "$RESULT_FILE"
    
    # 监控日志
    echo "--- 监控记录 ---" >> "$RESULT_FILE"
    if [ -f "$RESULT_DIR/monitor.log" ]; then
        cat "$RESULT_DIR/monitor.log" >> "$RESULT_FILE"
    fi
    echo "" >> "$RESULT_FILE"
    
    # 结论分析
    echo "--- 结论分析 ---" >> "$RESULT_FILE"
    
    EXPECTED_ALERTS=$((TEST_DURATION / CHECK_INTERVAL))
    
    if [ "$TOTAL_ALERTS" -eq "$EXPECTED_ALERTS" ]; then
        echo "结果: 未检测到告警抑制机制" >> "$RESULT_FILE"
        echo "说明: $TEST_DURATION 秒内产生了 $TOTAL_ALERTS 次告警，间隔约 $CHECK_INTERVAL 秒" >> "$RESULT_FILE"
        echo "风险: 长期挂死可能导致告警风暴" >> "$RESULT_FILE"
    elif [ "$TOTAL_ALERTS" -eq 1 ]; then
        echo "结果: 检测到告警抑制机制" >> "$RESULT_FILE"
        echo "说明: 仅产生 1 次告警，后续重复告警被抑制" >> "$RESULT_FILE"
    elif [ "$TOTAL_ALERTS" -eq 0 ]; then
        echo "结果: 异常 - 未产生任何告警" >> "$RESULT_FILE"
        echo "说明: 请检查线程是否真的被挂起" >> "$RESULT_FILE"
    else
        echo "结果: 需进一步分析" >> "$RESULT_FILE"
        echo "实际告警数: $TOTAL_ALERTS, 预期: $EXPECTED_ALERTS" >> "$RESULT_FILE"
    fi
    
    print_info "结果已保存到: $RESULT_FILE"
}

# 显示最终报告
show_summary() {
    print_step "10" "测试摘要"
    echo ""
    echo -e "${GREEN}========================================${NC}"
    cat "$RESULT_FILE"
    echo -e "${GREEN}========================================${NC}"
    echo ""
    echo "详细日志位置: $RESULT_DIR"
    echo "文件列表:"
    ls -la "$RESULT_DIR"
}

# 一键打包结果
package_results() {
    PACKAGE="/tmp/sda_watchdog_test_$(date +%Y%m%d_%H%M%S).tar.gz"
    tar czf "$PACKAGE" -C /tmp "$(basename $RESULT_DIR)" 2>/dev/null
    print_info "结果已打包: $PACKAGE"
    echo "可通过 SFTP/SCP 下载此文件"
}

#===============================================================================
# 主程序
#===============================================================================

main() {
    print_header
    
    # 创建结果目录
    mkdir -p "$RESULT_DIR"
    print_info "结果目录: $RESULT_DIR"
    
    # 检查 shell 模式
    check_shell_mode || exit 1
    
    # 查找线程
    find_target_thread || exit 1
    
    # 清理历史
    cleanup_history
    
    # 验证清理
    verify_cleanup || print_warn "继续测试"
    
    # 挂起线程
    hang_thread || exit 1
    
    # 启动监控
    monitor_alerts
    
    # 等待测试
    wait_for_test
    
    # 恢复线程
    recover_thread
    
    # 等待监控完成
    wait_monitor
    
    # 收集结果
    collect_results
    
    # 显示摘要
    show_summary
    
    # 打包结果
    package_results
    
    print_info "测试完成！"
}

# 处理中断信号
trap 'print_error "测试被中断"; recover_thread 2>/dev/null; exit 1' INT TERM

# 运行主程序
main
