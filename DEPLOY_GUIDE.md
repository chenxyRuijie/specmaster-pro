# SpecMaster Pro - Vercel 部署指南

## 部署步骤

### 1. 创建 GitHub Personal Access Token

1. 登录 GitHub: https://github.com
2. 点击右上角头像 → Settings
3. 左侧菜单 → Developer settings → Personal access tokens → Tokens (classic)
4. 点击 "Generate new token (classic)"
5. 填写 Note: `SpecMaster Deploy`
6. 勾选权限: `repo` (完整仓库权限)
7. 点击 "Generate token"
8. **复制生成的 token**（只显示一次）

### 2. 发送 Token 给我

把 token 发给我（消息会被加密），我会帮你：
- 创建仓库
- 推送代码
- 配置 Vercel 自动部署

### 3. 部署完成后

你会得到：
- GitHub 仓库链接
- Vercel 网站链接（国内可访问）
- 管理后台账号密码

---

## 或者：手动部署

如果不想给 token，你也可以手动操作：

### 手动步骤：

1. 在 GitHub 创建新仓库，命名为 `specmaster-pro`
2. 下载我提供的代码压缩包
3. 解压后推送到你的仓库
4. 访问 https://vercel.com
5. 用 GitHub 登录 Vercel
6. 导入 `specmaster-pro` 仓库
7. 点击 Deploy

我会生成完整的代码包和详细的推送命令。

---

## 建议

推荐 **方案1（给 token）**，因为：
- 我可以帮你完成所有配置
- 5分钟内网站就能上线
- Token 可以在部署后删除

你选哪种方案？
