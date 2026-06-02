# OpenCode 聊天记录导出工具

将 [OpenCode](https://github.com/anomalyco/opencode) AI 编程助手的对话历史导出为 **Markdown** / 纯文本 / JSON 格式。

## ✨ 功能特点

- **交互式选择** —— 列出所有会话，按编号选择导出哪个
- **智能过滤** —— 自动滤除终端命令、推理过程、文件内容等冗余信息，只保留对话
- **合并连续回复** —— 多条连续的 AI 回复自动合并，不会重复出现 "🤖 Assistant" 标题
- **三种格式** —— Markdown（默认）、纯文本、JSON
- **按日期分组** —— 列表按日期分隔，一目了然
- **新手友好** —— 首次运行自动检测数据库路径，确认即用

## 📦 安装 & 使用

### 前置条件

- Python 3.7+
- 已安装 [OpenCode](https://github.com/anomalyco/opencode)

### 下载脚本

```bash
curl -O https://raw.githubusercontent.com/RANGER-ALT823650/opencode-chat-exporter/main/export_opencode_chat.py
```

### 首次运行

```bash
python3 export_opencode_chat.py
```

首次运行会自动检测 OpenCode 数据库位置和导出目录，确认后保存配置。之后直接运行即可。

### 导出聊天记录

```bash
# 交互模式（推荐）—— 列出所有会话，选择导出
python3 export_opencode_chat.py

# 导出指定会话（按列表中的编号）
python3 export_opencode_chat.py <会话ID>

# 导出全部会话
python3 export_opencode_chat.py --all

# 导出到指定文件
python3 export_opencode_chat.py <会话ID> --file /path/to/chat.md

# 输出到终端（不保存文件）
python3 export_opencode_chat.py <会话ID> --stdout
```

### 交互模式说明

```
#    时间                   标题
--------------------------------------------------------------------------------
52    2026-06-02 08:32:45  opencode对话历史记录位置
51    2026-06-02 08:23:05  Greeting

50    2026-06-01 10:45:06  color_frequency.py 中文 README

49    2026-05-30 12:12:57  GPT2训练数据是否缺少parquet
48    2026-05-30 12:02:44  Karpathy GPT-2训练数据量与磁盘空间

共 52 个会话（#1 为最新）。
输入编号选择 (如 1,3,5-8)，输入 all 导出全部，输入 q 退出。

导出哪些? 1,3
格式: [1] Markdown  [2] 纯文本  [3] JSON (默认 1):
```

- `1` —— 导出会话 #1（最新的一条）
- `1,3,5` —— 导出 #1、#3、#5
- `1-5` —— 导出 #1 到 #5
- `all` —— 导出全部
- `q` —— 退出

### 重新配置路径

```bash
python3 export_opencode_chat.py --setup
```

## 📁 导出文件位置

默认导出到 `~/.local/share/opencode/HISTORY/` 目录，文件名格式为 `会话标题.md`。

可在首次配置或 `--dir` 参数中自定义。

## 🔧 命令行参数

| 参数 | 简写 | 说明 |
|------|------|------|
| `session_id` | — | 要导出的会话 ID（直接导出模式） |
| `--file` | `-f` | 指定输出文件路径 |
| `--format` | — | 输出格式：`markdown` / `plain` / `json`（默认 markdown） |
| `--all` | — | 导出全部会话 |
| `--dir` | `-d` | 指定导出目录 |
| `--db` | — | 指定数据库文件路径 |
| `--stdout` | — | 输出到终端而非保存文件 |
| `--setup` | — | 重新配置数据库和导出目录 |

## 🚫 自动过滤的内容

脚本会自动过滤以下内容，只保留真正的对话：

- 工具调用 / 终端命令执行
- AI 推理过程（reasoning blocks）
- Step 标记（step-start / step-finish）
- 文件读写、代码补丁内容
- 系统事件（模型切换等）

## 📄 导出示例

```markdown
# opencode对话历史记录位置

*2026-06-02 16:32:45*

## 👤 You (16:32:45)

我在哪里可以看到与opencode对话的历史记录？

## 🤖 Assistant (16:33:04)

OpenCode 的对话历史存储在 SQLite 数据库中。你可以通过以下方式查看：
- **列出所有会话**: \`opencode session list\`
- **导出某次会话为 JSON**: \`opencode export <sessionID>\`

## 👤 You (16:44:19)

如何按需求把聊天记录导出呢？

## 🤖 Assistant (16:44:25)

常用方法：
1. 列表查看所有会话 `opencode session list`
2. 导出某次会话为 JSON `opencode export <sessionID>`
```

## ❓ 常见问题

**Q: 数据库文件在哪里？**
A: 默认在 `~/.local/share/opencode/opencode.db`（macOS/Linux）。脚本首次运行会自动检测，如果位置不同可以手动输入。

**Q: macOS 提示 "无法验证开发者"？**
A: 这是 Python 脚本，直接用 `python3 export_opencode_chat.py` 运行，不受 macOS 签名限制。

**Q: 导出的文件为空？**
A: 某些会话可能只有工具调用没有实际对话内容，这些会自动跳过。
