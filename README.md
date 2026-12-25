# 序造 · 5 人 AI 毒舌圆桌会议室（云端 + 本地双栖版）

> 「一个人做决定总怕 AI 只会顺着你夸？让 5 个立场对立的智能体当场亮红灯把漏洞打碎。」

一个**纯 Python 标准库、零第三方依赖、零服务器成本**的多智能体对抗审题应用，支持 **本地实时运行** 与 **GitHub Actions + GitHub Pages 云端永久部署**（手机随时提 Issue 开会，自动回帖决议书并同步更新暗黑可视化看板）。

- **在线看板**：https://zhaxixiangba-cyber.github.io/xuzhao-ai-roundtable/

## 核心机制

1. **五席对立角色（`config.py`）**：毒舌观众（带 VETO 红灯一票否决权）、算法顾问、硬核考据（带 VETO 红灯一票否决权）、商业变现、总导演。
2. **两轮对抗闭环（`roundtable_engine.py`）**：首轮 4 席并发找致命硬伤亮灯 → 触发红灯打回总导演大刀重构 → 终轮 4 席独立复核打分 → 自动导出 Markdown 决议书、同步 `docs/data/` 并记录真实耗时与 Token 账单。
3. **双栖前端（`docs/index.html`）**：支持历史会话下拉切换与一键导出 `.md`；本地运行直连实时接口，GitHub Pages 云端自动切换至云端提交模式。

## 一、云端使用方式（手机 / 电脑随时可用，零服务器费）

1. **方式 A · 提 Issue 开会（手机最方便）**：在仓库点 `Issues -> New issue`，写上你的选题/决定提交（标题加 `[客气] ` 前缀可切对照组），GitHub Actions 约 10–20 秒跑完，直接在 Issue 下回复完整决议书并自动更新 GitHub Pages 看板。
2. **方式 B · 手动按钮触发**：打开 `Actions -> 5-AI Adversarial Roundtable (Cloud) -> Run workflow`，输入 `topic` 与模式即可运行。
3. **安全防刷**：工作流已限定仅仓库所有者本人可触发云端 API 调用，公开看板可安全分享展示而不暴露任何 Key。

## 二、本地实时使用

```powershell
# 首次独立使用可复制配置填入 Key（本机在序造目录下会自动复用 10 期 .env）
Copy-Item .env.example .env

# 方式 1：双击「启动圆桌.cmd」自动拉起服务并打开浏览器
# 方式 2：终端运行
python server.py --port 8765
# 浏览器打开 http://127.0.0.1:8765
```

## 三、GitHub Actions Secrets 清单

在仓库 `Settings -> Secrets and variables -> Actions` 配置：
- `LLM_API_KEY`
- `LLM_BASE_URL`（如 `https://api.deepseek.com`）
- `LLM_MODEL`（如 `deepseek-chat`）

并在 `Settings -> Pages` 开启 `Deploy from a branch` → `main` 分支 `/docs` 目录。

## 自检测试

```powershell
python run_cli.py --test
```
