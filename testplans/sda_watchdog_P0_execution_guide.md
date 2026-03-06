# SDA 告警抑制机制测试 - 执行指南

## 第一步：开启 SecureCRT 会话日志

### 操作步骤
1. 在 SecureCRT 中，点击菜单 **"文件" → "会话日志" → "开始记录"**
   - 或者使用快捷键：`Alt + L`
   
2. 选择保存位置，建议命名格式：
   ```
   sda_watchdog_test_20250303_0900.log
   ```

3. 确认日志已开启（窗口标题或状态栏会有指示）

> 💡 **提示**: 日志会记录所有输入的命令和输出，比截图完整得多。

---

## 第二步：预置检查（5分钟）

按顺序执行以下命令，每执行一条检查输出是否符合预期：

```bash
# 1. 进入 shell 模式
run-system-shell
# 预期: 提示符变成 "~ #"

# 2. 查找目标线程
ps -eL | grep unit0_thread
# 预期输出示例:
# 10224 11911 ?  00:04:53 unit0_thread
#  ↑PID   ↑TID
# 记住这两个数字！

# 3. 清理历史日志（重要！）
# 方法A: 如果 clear 命令可用
clear logging

# 方法B: 如果 clear 不可用，直接清空日志文件
echo "" > /var/log/messages

# 4. 清理历史 bcktrc 文件
rm -f /var/tmp/coredump/bcktrc-unit0_thread-*

# 5. 确认清理成功（应该无输出）
show logging | in HA_SELF_CHECK
ls /var/tmp/coredump/bcktrc-unit0_thread-* 2>/dev/null

# 6. 记录开始时间
date
# 记录下这个时间，这是 T+0
```

---

## 第三步：挂起线程（关键步骤）

```bash
# 使用 gdb 附加到线程 TID（上面获取的数字，如 11911）
gdb att 11911
```

### 预期输出：
```
GNU gdb (GDB) 9.2
...
Attaching to process 11911
Reading symbols from /sbin/xgs.sda.sw...
(No debugging symbols found in /sbin/xgs.sda.sw)
...
--Type <RET> for more, q to quit, c to continue without paging--
```

### 操作：
1. **按回车键**（Enter）—— 这会让线程停在当前位置
2. 此时线程已被冻结，进入挂死状态

---

## 第四步：等待期（15分钟）

线程已挂死，现在进入等待期。

### 这期间你可以：

**方案A：全自动等待（推荐）**
- 直接等待 15 分钟，什么都不做
- 15分钟后回来继续下一步

**方案B：分阶段检查（如果你想观察过程）**

在 **第3分钟**、**第6分钟**、**第9分钟**、**第12分钟**、**第15分钟** 分别执行：

```bash
# 新开一个窗口/标签页连接到同一台设备
# 或者如果当前在 shell，可以后台执行

# 检查当前告警数量
grep -c "HA_SELF_CHECK" /var/log/messages

# 查看最新告警内容
show logging | in HA_SELF_CHECK

# 查看 bcktrc 文件数量
ls /var/tmp/coredump/bcktrc-unit0_thread-* 2>/dev/null | wc -l
```

---

## 第五步：恢复线程（15分钟后）

回到 gdb 会话窗口：

```bash
# 1. 退出 gdb（会自动 detach 线程）
q
```

### 预期提示：
```
A debugging session is active.

        Inferior 1 [process 11911] will be detached.

Quit anyway? (y or n)
```

### 操作：
输入 `y` 确认

### 预期输出：
```
Detaching from program: /sbin/xgs.sda.sw, process 11911
[Inferior 1 (process 11911) detached]
~ #
```

✅ **线程已恢复**

---

## 第六步：收集结果（测试后10分钟）

线程恢复后，继续观察 10 分钟：

```bash
# 1. 记录恢复时间
date

# 2. 统计总告警次数
echo "=== 总告警次数 ==="
grep -c "HA_SELF_CHECK" /var/log/messages

# 3. 查看所有告警详情
echo "=== 告警详情 ==="
show logging | in HA_SELF_CHECK

# 4. 统计 bcktrc 文件
echo "=== bcktrc 文件列表 ==="
ls -la /var/tmp/coredump/bcktrc-unit0_thread-*

# 5. 检查是否有恢复日志
echo "=== 恢复相关日志 ==="
show logging | in -i "recover\|restore\|resume\|ok"

# 6. 对比线程 PID（确认进程未重启）
echo "=== 当前线程信息 ==="
ps -eL | grep unit0_thread
```

**观察 10 分钟后，再次检查：**
```bash
# 确认没有新的告警产生
grep -c "HA_SELF_CHECK" /var/log/messages
```

---

## 第七步：关闭日志并提交

### 关闭 SecureCRT 会话日志
1. 点击菜单 **"文件" → "会话日志" → "停止记录"**
2. 或者快捷键：`Alt + L`

### 把日志文件发给我
- 找到你保存的 `.log` 文件
- 直接上传到当前对话即可

---

## 快速检查清单

执行前勾选：
- [ ] SecureCRT 会话日志已开启
- [ ] 已进入 `run-system-shell`
- [ ] 已获取 PID 和 TID
- [ ] 已清理历史日志和 bcktrc

执行中：
- [ ] gdb attach 成功
- [ ] 已按回车让线程停止
- [ ] 已等待 15 分钟

执行后：
- [ ] gdb detach 成功（输入 q → y）
- [ ] 已收集告警数据
- [ ] 已观察 10 分钟确认无新告警
- [ ] SecureCRT 日志已关闭
- [ ] 日志文件已保存

---

## 预期结果速查

### 如果无告警抑制机制（预期）：
```
总告警次数: 5
告警间隔: 约 3 分钟
bcktrc 文件: 5 个
每次告警内容: 完全相同
```

### 如果有告警抑制机制（意外发现）：
```
总告警次数: 1（或逐次减少）
bcktrc 文件: 1 个（或逐次减少）
```

---

## 遇到问题？

| 问题 | 解决方法 |
|------|---------|
| gdb 提示 "No such file" | 检查 TID 是否正确 |
| clear logging 不存在 | 使用 `echo "" > /var/log/messages` |
| 找不到 unit0_thread | 尝试 `ps -eL | grep sda` 查找其他线程 |
| 等待时连接断开 | 检查设备的 idle timeout 设置 |

---

**开始执行吧！15分钟后见。**

执行过程中有任何异常，随时截图或复制文字给我。
