# 面面俱到 · 模拟面试多智能体

[![CI](https://github.com/Jiyue0321/gdut-homework4/actions/workflows/ci.yml/badge.svg)](https://github.com/Jiyue0321/gdut-homework4/actions/workflows/ci.yml)

> 粘贴一份简历和一份岗位 JD（或直接上传 PDF），让 HR、技术、压力三位 AI 面试官轮流发难。

**在线体验**：<https://interview-agent-test.streamlit.app>

> 该地址是 **Streamlit 主站**。Vue 版界面由 FastAPI 提供，Streamlit Cloud 不会启动 FastAPI，
> 因此需要在侧边栏「Vue前端」中通过 `VUE_APP_URL` 指向独立部署的服务，或在本机按
> [Vue 版部署说明](docs/deploy-vue.md) 双进程运行。

> 免费实例无访问时会休眠，冷启动约 30–60 秒，期间页面显示「Your app is waking up」，等待即可。
> 演示或答辩前请提前打开一次预热。

**界面原型**：`prototype/index.html`，浏览器直接打开即可（单文件、零依赖、无需构建）。
前台 3 页 + 后台 4 页的高保真交互原型，不接后端，用于展示下一版界面设计；
打开方式、演示数据边界与答辩截图清单见 [prototype/README.md](prototype/README.md)。

**只读后台**：运行主站后，侧边栏进入「后台管理」，可查看题库统计、系统配置与本次会话的
模型/工具调用记录。数据全部来自真实系统，**不写任何内容**——跨会话统计需要持久化，见
[原型后台接口约定](docs/prototype-api.md) §5.2。

应届生和转行者缺的往往不是题库，而是**有人像真实面试官一样追问到底，并告诉你差在哪里**。
本项目用多智能体协作复现真实面试：先读简历与岗位，找出能力缺口，再针对缺口定向出题、
逐层追问、交叉拷问，最后给出一份可执行的复盘报告。

## 功能

- **简历 × 岗位缺口雷达**：把 JD 要求、简历自评、面试实测三组能力画在同一张雷达图上
- **文件导入**：简历与 JD 支持直接上传 PDF / TXT / Markdown，自动抽取文字后可再编辑
- **三类面试官**：HR、技术、压力面试官各有考察侧重与评分口径
- **行业定制题库**：98 道参考题覆盖后端、前端、AI、数据分析、测试、嵌入式、产品运营、金融科技
  等 9 个行业，按 JD 自动识别或手动指定
- **自适应追问**：回答含糊或缺量化依据时，追问一次
- **交叉拷问**：针对最弱的一题，三位面试官轮流发难并独立打分
- **复盘报告**：加权总分、逐题证据、改进建议与话术模板，可导出 Markdown 或 PDF

## 架构

```
Streamlit 界面（5 步向导）
  └─ agent/orchestrator.py         确定性状态机：阶段流转、题量上限、评分聚合
       ├─ agent/agents/*            无状态智能体：简历分析 / 岗位分析 / 面试官 / 评估 / 报告
       ├─ agent/llm.py              结构化 JSON 输出（OpenAI 兼容接口）
       └─ agent/tools.py            ToolProvider ─┬─ LocalTools（进程内直调）
                                                  └─ MCPTools（stdio 子进程）
                                                       └─ mcp_server/interview_server.py
                                                          确定性工具：缺口匹配、抽题、
                                                          评分聚合、报告渲染（MD/PDF）
```

设计取向：**智能体的自主性用在提问与追问，关键流程由代码保证可复现、可测试。**
评分不交给模型自由发挥——大模型产出 rubric 与维度分，加权、裁剪、交叉合并全部由确定性代码完成。

## 目录

| 目录 | 说明 |
| --- | --- |
| `app.py` | Streamlit 入口与 5 步向导 |
| `pages/` | 只读后台页（概览 / 题库 / 配置 / 运行日志），与主站共享会话 |
| `agent/` | 编排器、智能体、LLM 封装、确定性工具客户端、语音接口 |
| `mcp_server/` | MCP 工具服务、评分函数、题库、路径沙箱 |
| `ui/` | 页面与组件（雷达图、评分卡、对话记录、报告） |
| `prototype/` | 高保真界面原型，单文件静态页，见 [prototype/README.md](prototype/README.md) |
| `frontend/` | 按原型实现的 Vue 3 界面 |
| `interview_api.py` | Vue 的 FastAPI 服务，复用原有面试编排器、模型客户端和工具 |
| `Dockerfile` / `render.yaml` | Vue + FastAPI 的一体化镜像与 Render 部署模板，见 [部署说明](docs/deploy-vue.md) |
| `tests/` | 单元测试与 golden 集成测试 |
| `scripts/` | 真实模型冒烟、HF Space 部署、Cloudflare 临时隧道三个脚本 |
| `deploy/` | Hugging Face Space 的 README 模板（Docker SDK，需要 PRO） |
| `docs/` | 需求、设计、冲刺复盘、稳定性验证、原型接口约定 |
| `workspace/` | 导出的面试报告（沙箱目录） |

## 快速开始

**Windows 一键启动**：双击 `start.bat`。脚本会自动创建 `.venv`、安装依赖、
在缺少 `.env` 时从模板复制一份并打开编辑，然后启动服务。

手动启动：

```bash
python -m venv .venv
.venv\Scripts\activate          # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # 填入 API Key
streamlit run app.py
```

浏览器打开 <http://localhost:8501>。模型接口为 OpenAI 兼容协议，默认 DeepSeek，
可通过 `OPENAI_BASE_URL` / `OPENAI_MODEL` 切换到通义千问、智谱 GLM。

### Vue 版 AI 面试

需要 Python 3.13 或 3.14、Node.js 24，以及一个项目支持的模型 API Key。在项目根目录的 `.env` 中设置服务地址、模型名称和 `OPENAI_API_KEY`。已有 `.env` 时直接编辑，首次配置可从 `.env.example` 复制。

在项目根目录执行以下命令。已有 `.venv` 可以跳过创建虚拟环境。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn interview_api:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000>。Vue 支持简历和 JD 文件导入、真实 AI 出题与评分、追问、交叉拷问、复盘报告和 Markdown / PDF 导出。后台可查看题库、当前配置及本场模型与工具日志。模型密钥由 Python 读取。

**在 Streamlit 里查看 Vue**：主站侧边栏新增「Vue前端」页。本机同时启动 `uvicorn` 后，
该页默认嵌入 `http://127.0.0.1:8000`；云端则在 Streamlit Secrets 配置
`VUE_APP_URL = "https://你的服务地址"`。不想绑卡时可用 `scripts/serve_public.ps1`
起一个 Cloudflare 临时隧道，完整步骤见 [Vue 版部署说明](docs/deploy-vue.md)。

开发 Vue 时，可以保持 Python 服务运行，在另一个终端从项目根目录执行 `npm.cmd --prefix frontend run dev`，然后访问 <http://127.0.0.1:5173>。Vite 将 `/api` 请求转发到 8000 端口。接口文档在 <http://127.0.0.1:8000/docs>。

会话保存在 Python 进程内，当前标签页刷新可继续。结束会话、重启服务或空闲超过一小时后，需要重新开始面试。Python 服务使用单个进程保存会话。

#### Vue 与 Python 的接口

| 操作 | API | Python 服务负责 |
| --- | --- | --- |
| 读取配置与题库 | `GET /api/config` 和 `GET /api/questions` | 返回有效的配置、行业及项目题库 |
| 导入文件 | `POST /api/documents/extract?filename=…` | 解析 PDF、TXT 和 Markdown，返回可编辑文字 |
| 开始与恢复 | `PUT` 和 `GET /api/interviews/{id}` | 分析简历与 JD，返回当前题目、评分标准和进度 |
| 提交回答 | `POST /api/interviews/{id}/answers` | 验证作答，评分、追问、推进面试并生成报告 |
| 重试 | `POST /api/interviews/{id}/retry` | 从失败的出题、交叉拷问或复盘阶段继续 |
| 下载 | `GET /api/interviews/{id}/report/{format}` | 从同一份报告数据渲染 Markdown 或 PDF |
| 结束面试 | `DELETE /api/interviews/{id}` | 清理会话及预取资源 |

Vue 在当前标签页的会话存储中保留会话 ID。提交作答和重试需要带最新的 `revision`，服务端发现进度已更新时返回 `409`，读取最新会话后即可继续。

## 测试

```bash
pytest                  # 单元 + golden 集成测试，不调用真实模型
pytest -m slow          # 需要真实 API Key 的联调测试
pytest --cov=agent --cov=mcp_server --cov=ui --cov=pages --cov=app --cov=interview_api --cov-report=term-missing
python scripts/smoke_real_llm.py          # 真实模型冒烟：默认 dry-run，只检查配置与工具链
python scripts/smoke_real_llm.py --run    # 真跑完整 6 题，会消耗 API 额度
```

当前 **197 passed / 1 deselected**，语句覆盖率 **87%**（`agent` / `mcp_server` / `ui` / `pages` / `app.py` / `interview_api.py`，
共 2459 条语句，未覆盖 312 条）。

| 模块 | 覆盖率 | 说明 |
| --- | --- | --- |
| `agent/orchestrator.py` | 94% | 状态机主路径与失败分支 |
| `agent/telemetry.py` | 93% | 观测层：调用计数、耗时、失败标记与事件上限 |
| `mcp_server/pdf_report.py` | 95% | 含字体未内嵌时的回退分支 |
| `mcp_server/toolkit.py` | 94% | 缺口匹配、抽题、评分聚合 |
| `ui/` | 81–90% | 页面渲染与下载按钮 |
| `pages/` | 83% | 只读后台与 Vue 入口页；后台统计卡与表格渲染已覆盖，会话态概览分支未铺满 |
| `interview_api.py` | 90% | Vue 的 HTTP 接口：会话生命周期、`revision` 冲突、重试与报告导出 |
| `mcp_server/interview_server.py` | 0% | 仅由 `tests/integration/test_mcp_server.py` 以子进程方式调用，`coverage` 不跨进程统计 |
| `agent/voice.py` | 0% | 只有 Protocol 与 `NotImplementedError` 占位，无逻辑可测 |

CI（`.github/workflows/ci.yml`）在每次 `push` 与 `pull_request` 到 `main` 时自动执行同一套命令，
完整覆盖率报告作为 Actions 产物提供下载。

## 部署

线上实例：<https://interview-agent-test.streamlit.app>（Streamlit Community Cloud，从本仓库直接部署）

Streamlit Cloud 直接从 GitHub 部署。密钥写在应用的 Secrets 中：

```toml
OPENAI_API_KEY = "sk-..."
OPENAI_MODEL = "deepseek-chat"
# 可选：独立部署的 Vue + FastAPI 地址，供侧边栏「Vue前端」嵌入
VUE_APP_URL = "https://你的服务地址"
```

部署注意事项：

- **冷启动**：免费实例无访问时休眠，唤醒约 30–60 秒。
- **工具路径**：`agent/tools.py` 提供 `LocalTools`（进程内直调）与 `MCPTools`（stdio 子进程）
  两套等价实现，用 Secrets 中的 `USE_MCP` 切换。云端若 MCP 子进程受限，设
  `USE_MCP = "false"` 走进程内直调即可，功能一致。
- **PDF 字体**：中文字体 `assets/fonts/SimHei.ttf` 随仓库分发，`mcp_server/pdf_report.py` 会优先内嵌它；
  都找不到时回退到 reportlab 的 `STSong-Light` CID 字体（此时中文能否显示取决于阅读器）。
  **判据是文件大小而不是肉眼看中文**：导出的 PDF 若只有十几 KB，说明走了回退（内嵌字体的报告 ≥35 KB）。
  报告页在未内嵌时会直接提示；`tests/unit/test_pdf_font.py` 也断言了这一点。
- **模型选择**：`deepseek-chat` 单题约 3 秒；`deepseek-flash` 带推理 token，延迟约翻倍，
  对 N5 的「单题 ≤3 秒」指标有压力，演示与测试建议用 `deepseek-chat`。

### Vue 版独立部署

Streamlit Cloud 只执行 `streamlit run app.py`，不会启动 `interview_api.py`，所以 Vue 页面
**不可能只靠 Streamlit 部署就出现**。正确做法是把 Vue + FastAPI 单独部署一份：

```bash
# 任意支持 Docker 的平台，仓库已提供 Dockerfile 与 render.yaml
docker build -t mockstar .
docker run --rm -p 8000:8000 --env-file .env mockstar
```

- **无卡临时方案（推荐先试）**：本机启动 `uvicorn`，再运行
  `.\scripts\serve_public.ps1`，用 Cloudflare Quick Tunnel 得到一个 `trycloudflare.com`
  地址，写进 `VUE_APP_URL` 即可；不需要注册、不需要绑卡，电脑保持开机即可；
- Render：Dashboard → New → Blueprint → 选择本仓库，填 `OPENAI_API_KEY`；
  若注册时强制绑卡，跳过；
- Hugging Face Spaces：Docker SDK **需要 PRO**；免费新账号不可用。有 PRO 时可用
  `deploy/huggingface/README.md` 与 `scripts/deploy_hf.ps1` 一条命令部署；
- 部署完成后把地址写入 Streamlit Secrets 的 `VUE_APP_URL`，主站侧边栏「Vue前端」会自动嵌入。

完整步骤、验证清单与常见问题见 [Vue 版部署说明](docs/deploy-vue.md)。

## 团队

| 学号 | 姓名 | 分工 |
| --- | --- | --- |
| - | - | - |

## 文档

| 文档 | 内容 |
| --- | --- |
| [软件需求规格说明书](docs/requirements.md) | F1–F11 功能需求、N1–N8 非功能需求、验收标准与代码对应表 |
| [Alpha 冲刺复盘](docs/alpha冲刺总结.md) | 现状盘点、现存问题、落地方案、冲刺目标、计划 vs 实际、后半段增量与博客素材 |
| [成员分工与工作量](docs/alpha冲刺成员分工.md) | S1–S12 任务的交付物、人天与占比 |
| [云端稳定性验证记录](docs/stability-check.md) | 冷启动、MCP 路径、PDF 字体、完整流程的实测数据 |
| [真实模型冒烟回归记录](docs/smoke-real-llm.md) | 真 DeepSeek 跑完整链路的脚本、判定条件与实测记录 |
| [原型后台接口约定](docs/prototype-api.md) | 后台各页数据来源、Alpha 只读实现记录与 Beta 持久化 A 计划 |
| [原型说明](prototype/README.md) | 打开方式、技术栈、演示数据边界、答辩截图与录屏清单 |
| [Vue 版部署说明](docs/deploy-vue.md) | Streamlit 看不到 Vue 的原因、无卡临时隧道、Render / HF 部署 |
| [v0.9.0 Release 正文](docs/release-notes-v0.9.0.md) | Alpha 基线版本的发布说明 |

设计说明书（系统设计 34 页、数据库设计 24 页）见 `docs/` 下两份 PDF。
