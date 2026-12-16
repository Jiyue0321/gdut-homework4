# 面面俱到 · 模拟面试多智能体

[![CI](https://github.com/Jiyue0321/gdut-homework4/actions/workflows/ci.yml/badge.svg)](https://github.com/Jiyue0321/gdut-homework4/actions/workflows/ci.yml)

> 粘贴一份简历和一份岗位 JD（或直接上传 PDF），让 HR、技术、压力三位 AI 面试官轮流发难。

**[在线体验](https://gdut-homework4.vercel.app/)**（Vue · Vercel） · [打开 Streamlit 版](https://interview-agent-test.streamlit.app/)

> 仓库里同时保留两套界面：**Vue（Vercel，Beta 主站）** 与 **Streamlit（社区云，后端宿主）**。
> 两者共用 `agent/` 里的同一套编排器、模型客户端与工具，接口由 `interview_api.py` 暴露；
> Streamlit 进程额外把这份 API 挂载在 `/mockstar` 下，供 Vercel 通过重写规则调用。

> 免费实例无访问时会休眠，冷启动约 30–60 秒，期间页面显示「Your app is waking up」，等待即可。
> 演示或答辩前请提前打开一次预热。

**界面原型**：`prototype/index.html`，浏览器直接打开即可（单文件、零依赖、无需构建）。
前台 3 页 + 后台 4 页的高保真交互原型，不接后端，用于展示下一版界面设计；
打开方式、演示数据边界与答辩截图清单见 [prototype/README.md](prototype/README.md)。

**后台管理**：顶部导航进入「后台管理」，可查看题库统计、系统配置、模型/工具调用记录，
以及**跨会话的面试历史**（详情、导出、删除与聚合统计）。历史与调用日志写入 Turso，
未配置存储时退回进程内数据，页面会标注当前存储状态。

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
- **语音作答与朗读**（Beta）：浏览器录音 → 16 kHz PCM → 讯飞语音听写转文字；题目用浏览器 TTS 朗读
- **持久化与历史**（Beta）：面试与逐题记录写入 Turso（libSQL over HTTPS），可查询历史列表；
  未配置时自动退回进程内存储，不影响主流程

## 架构

Beta 的线上主站是 **Vue 3（`frontend/`，部署在 Vercel）**，后端统一由 **FastAPI（`interview_api.py`）**
提供 `/api/*`；Streamlit（`app.py` + `ui/`）保留为兼容入口，同时作为 API 的部署宿主。

```
Vue 3 前端（frontend/，Vercel 主站）
  ├─ src/InterviewView.vue          录入 → 面试 → 复盘；录音转写与题目朗读
  ├─ src/AdminView.vue              题库 / 历史 / 系统配置 / 运行日志
  └─ src/useRecorder.js             浏览器录音 → 16 kHz PCM → POST /api/asr
        │  HTTPS  /api/*
        ▼
FastAPI（interview_api.py，挂载 frontend/dist；在 Streamlit 上额外挂到 /mockstar）
  ├─ agent/store.py                 持久化：Turso / MemoryStore / NullStore
  ├─ agent/asr_xfyun.py             讯飞语音听写（流式 WebSocket）
  └─ agent/orchestrator.py          确定性状态机：阶段流转、题量上限、评分聚合
       ├─ agent/agents/*            无状态智能体：简历分析 / 岗位分析 / 面试官 / 评估 / 报告
       ├─ agent/llm.py              结构化 JSON 输出（OpenAI 兼容接口）
       └─ agent/tools.py            ToolProvider ─┬─ LocalTools（进程内直调）
                                                  └─ MCPTools（stdio 子进程）
                                                       └─ mcp_server/interview_server.py
                                                          确定性工具：缺口匹配、抽题、
                                                          评分聚合、报告渲染（MD/PDF）

Streamlit 界面（app.py + ui/，兼容入口与后端宿主，顶部三视图：前台 / 后台 / 规则）
  ├─ ui/theme.py                    设计令牌 + 全局样式（唯一 CSS 出口）
  ├─ ui/shell.py                    路由表、顶部导航、页脚
  └─ ui/front.py                    与 Vue 共用同一套编排器与工具
```

设计取向：**智能体的自主性用在提问与追问，关键流程由代码保证可复现、可测试。**
评分不交给模型自由发挥——大模型产出 rubric 与维度分，加权、裁剪、交叉合并全部由确定性代码完成。
Vue 与 Streamlit 两套界面共用 `agent/` 与 `mcp_server/`，差异只在展示层。

## 目录

| 目录 | 说明 |
| --- | --- |
| `app.py` | Streamlit 入口（兼容界面与 API 部署宿主）：只负责 `st.navigation` 路由与注入主题 |
| `ui/` | Streamlit 界面代码：`theme.py`（设计令牌 + CSS）、`shell.py`（导航）、`components.py`（HTML 组件）、`front.py` / `interview.py` / `report.py` / `admin.py` / `rules.py`（五个页面模块） |
| `agent/` | 编排器、智能体、LLM 封装、确定性工具客户端、持久化（`store.py`）与语音接口 |
| `mcp_server/` | MCP 工具服务、评分函数、题库、路径沙箱 |
| `prototype/` | 高保真界面原型，单文件静态页，见 [prototype/README.md](prototype/README.md) |
| `frontend/` | Vue 3 主站（Vercel 部署），含前台面试与后台管理 |
| `interview_api.py` | Vue 的 FastAPI 服务，复用原有面试编排器、模型客户端和工具 |
| `tests/` | 单元测试与 golden 集成测试 |
| `scripts/` | 真实模型冒烟脚本 `smoke_real_llm.py`（默认 dry-run） |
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

### Streamlit 版界面（兼容入口与后端宿主）

线上主站是 Vue（见下一节），Streamlit 版保留同一套功能，也用于本地零构建调试与托管 `/mockstar/api/*`。

| 视图 | 地址 | 内容 |
| --- | --- | --- |
| 前台应用 | `/` | 录入简历与 JD → 逐题作答 → 复盘报告，三步步骤条与题卡 |
| 后台管理 | `/admin` | 数据概览 / 题库管理 / 系统配置 / 运行日志，四个顶部标签 |
| 交互与规则说明 | `/rules` | 页面流转、交互规则与数据范围，纯静态 |

界面样式全部来自 `ui/theme.py`：主色 `#2E5EAA`、卡片 14px 圆角、顶栏渐变。
需要改配色时只改这一个文件，页面代码不用动。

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

开发 Vue 时，可以保持 Python 服务运行，在另一个终端从项目根目录执行 `npm.cmd --prefix frontend run dev`，然后访问 <http://127.0.0.1:5173>。Vite 将 `/api` 请求转发到 8000 端口。接口文档在 <http://127.0.0.1:8000/docs>。

会话在内存中保存，同时把可序列化状态写入持久化层：当前标签页刷新、进程重启或空闲超过一小时后，只要存储可用，`GET /api/interviews/{id}` 会重建编排器继续作答；未配置 Turso 时退回内存会话，重启后需重新开始。

#### Beta 新增的可选配置

对话模型是必需项；语音与持久化都采用「有配置就启用、没配置就降级」的策略，缺省不会报错：

| 配置项 | 作用 | 缺省行为 |
| --- | --- | --- |
| `VOICE_ENABLED` | 语音总开关，`true` 时前端显示录音与朗读按钮 | `false`，前端隐藏语音按钮 |
| `XFYUN_APP_ID` / `XFYUN_API_KEY` / `XFYUN_API_SECRET` | 讯飞语音听写（流式版）凭证 | 未填则 `/api/asr` 返回 503 |
| `XFYUN_ASR_LANGUAGE` | 识别语种，`zh_cn` 或 `en_us` | `zh_cn` |
| `XFYUN_WS_PROXY` | 仅在需要走 HTTP 代理才能连外网时填写（如本地 `http://127.0.0.1:7897`） | 不填则直连 |
| `TURSO_DATABASE_URL` / `TURSO_AUTH_TOKEN` | Turso / libSQL 连接信息（URL 用 `https://…`） | 未填则退回进程内存储 |
| `API_ACCESS_TOKEN` | 访问口令，配置后所有 `/api/*`（`/api/questions` 除外）必须携带 `X-API-Token` 或 `Authorization: Bearer` | 不填则接口保持开放，仅适合本地或内网演示 |
| `API_RATE_LIMIT_PER_MINUTE` / `API_RATE_LIMIT_BURST` | 按来源 IP 的令牌桶限流（每分钟次数 / 突发上限） | 默认 `120` / `40`，设为 `<=0` 关闭 |

录音在浏览器端用 `OfflineAudioContext` 重采样成 16 kHz / 16 bit 单声道 PCM（1280 字节一帧，40 ms），
服务端不依赖 ffmpeg。持久化走 Turso 的 HTTP pipeline（`POST /v2/pipeline`），只依赖 `requests`，
不需要原生 `libsql` 扩展，也能跑在 Streamlit Community Cloud 上。
前端可通过 `GET /api/config` 的 `voice` 与 `storage` 字段判断当前能力。

若后端配置了 `API_ACCESS_TOKEN`，页面收到 401 后会提示输入服务口令，并通过
`X-API-Token` 发送。手动输入的口令只保留在当前页面内存中，刷新后需重新输入。
兼容演示用的 `VITE_SITE_GATE` 会写进公开构建文件，切勿用它保存私密口令。
公开页面只为本标签页的面试显示详情、导出和删除入口。该限制只影响界面，
未配置后端口令时，访问者仍能直接读写历史接口。请勿在公开演示中录入敏感信息。

#### Vue 与 Python 的接口

| 操作 | API | Python 服务负责 |
| --- | --- | --- |
| 读取配置与题库 | `GET /api/config` 和 `GET /api/questions` | 返回前台渲染所需的配置、行业及项目题库（Prompt 等内部资产不在此接口） |
| 后台内部配置 | `GET /api/admin/config` | 返回 Prompt 模板与行业关键词，受访问口令保护 |
| 导入文件 | `POST /api/documents/extract?filename=…` | 解析 PDF、TXT 和 Markdown，返回可编辑文字 |
| 开始与恢复 | `PUT` 和 `GET /api/interviews/{id}` | 分析简历与 JD，返回当前题目、评分标准和进度；内存未命中时从持久化状态恢复 |
| 提交回答 | `POST /api/interviews/{id}/answers` | 验证作答，评分、追问、推进面试并生成报告 |
| 重试 | `POST /api/interviews/{id}/retry` | 从失败的出题、交叉拷问或复盘阶段继续 |
| 下载 | `GET /api/interviews/{id}/report/{format}` | 从同一份报告数据渲染 Markdown 或 PDF |
| 结束面试 | `DELETE /api/interviews/{id}` | 清理会话及预取资源 |
| 语音转写 | `POST /api/asr` | 接收 16 kHz / 16 bit 单声道 PCM，调用讯飞语音听写返回文本 |
| 面试历史 | `GET /api/history?limit=&offset=&industry=&phase=` | 分页与筛选读取持久化面试记录，响应含 `total` |
| 历史详情 | `GET /api/history/{id}` | 返回单场摘要、逐题问答与模型/工具调用统计 |
| 历史导出 / 删除 | `GET /api/history/{id}/report/{format}`、`DELETE /api/history/{id}` | 不依赖内存会话导出报告；删除摘要、答案、状态与日志 |
| 聚合统计 | `GET /api/stats?days=7` | 总数、完成率、平均分、阶段分布与按天趋势 |

Vue 在当前标签页的会话存储中保留会话 ID。提交作答和重试需要带最新的 `revision`，服务端发现进度已更新时返回 `409`，读取最新会话后即可继续。

#### 部署 Vue 到 Vercel

将 Vercel 项目的根目录设为 `frontend`。项目会按 `frontend/vercel.json` 构建 Vue 并将
`/api/*` 转发到 Streamlit Cloud 上的 `/~/+/mockstar/api/*`。Streamlit Cloud 继续以
`app.py` 为入口，通过应用 Secrets 读取模型密钥。更新后端后，可通过 Vercel 站点的
`/api/config` 检查接口是否返回 JSON，随后从 Vue 页面验证面试流程。
若后端启用了 `API_ACCESS_TOKEN`，请在页面提示时输入口令。遇到 Streamlit 休眠时，
点击「打开后端页面」唤醒应用，待面试界面加载后回到 Vue 页面点击「重新连接」。

## 测试

```bash
pytest                  # 单元 + golden 集成测试，不调用真实模型
pytest -m slow          # 需要真实 API Key / 浏览器的联调测试
pytest --cov=agent --cov=mcp_server --cov=ui --cov=app --cov=interview_api --cov-report=term-missing
python scripts/smoke_real_llm.py          # 真实模型冒烟：默认 dry-run，只检查配置与工具链
python scripts/smoke_real_llm.py --run    # 真跑完整 6 题，会消耗 API 额度
python scripts/smoke_asr.py               # 语音链路冒烟：校验签名并录入一段麦克风音频
```

浏览器级冒烟测试（Playwright）默认不跑，需要先构建前端并安装浏览器：

```bash
cd frontend && npm install && npm run build && cd ..
pip install -r requirements-browser.txt
playwright install chromium
pytest tests/browser -m slow
```

用例会启动一个挂载 `frontend/dist` 的本地 uvicorn，使用脚本化假模型与内存存储，
覆盖三视图切换、示例填充、6 轮作答、复盘报告与「再面一次」，以及历史统计/筛选/分页、
存储降级与构建期口令，全程不访问真实大模型。

当前 **412 passed / 11 deselected**（10 条浏览器用例与 1 条真实模型冒烟默认跳过），语句覆盖率 **95%**（3493 条语句，未覆盖 186 条；统计范围
`agent` / `mcp_server` / `ui` / `interview_api.py`）。Beta 新增的 `agent/store.py` 与
`agent/asr_xfyun.py` 均有独立单元测试，网络交互全部打桩，CI 不会连接真实 Turso 或讯飞。

| 模块 | 覆盖率 | 说明 |
| --- | --- | --- |
| `agent/orchestrator.py` | 97% | 状态机主路径与失败分支 |
| `agent/telemetry.py` | 92% | 观测层：调用计数、耗时、失败标记与事件上限 |
| `agent/store.py` | 99% | Turso pipeline、内存存储与历史聚合 |
| `agent/asr_xfyun.py` | 98% | 讯飞签名、分帧与错误码映射 |
| `mcp_server/pdf_report.py` | 95% | 含字体未内嵌时的回退分支 |
| `mcp_server/toolkit.py` | 95% | 缺口匹配、抽题、评分聚合 |
| `ui/` | 78–100% | 页面渲染、下载按钮、HTML 组件与页面外壳 |
| `ui/components.py` | 97% | 步骤条、统计卡、题卡、轮次卡等纯函数组件 |
| `ui/interview.py` | 92% | 录入、作答、追问与已答题翻页 |
| `ui/report.py` | 83% | 报告渲染、交叉拷问与导出文件名 |
| `ui/admin.py` | 78% | 只读后台四个标签页；会话态概览分支未铺满 |
| `mcp_server/interview_server.py` | 98% | 工具注册与调用；子进程专属分支不计入 |
| `agent/voice.py` | 100% | 语音能力的装配入口：按配置在 `NoopASR` 与讯飞实现之间切换 |

CI（`.github/workflows/ci.yml`）分两个 job：`pytest` 在每次 `push` 与 `pull_request` 到 `main`
时执行默认用例并上传覆盖率报告；`browser` 在推送到 `main` 或手动触发时先构建前端、安装 Chromium，
再跑 10 条 Playwright 用例。

## 部署

线上实例：

- **Vue 主站（Vercel）**：<https://gdut-homework4.vercel.app/>，通过 `frontend/vercel.json` 把 `/api/*` 重写到 Streamlit 的 `/~/+/mockstar/api/*`；
- **Streamlit（Community Cloud）**：<https://interview-agent-test.streamlit.app>，既是兼容界面，也是 API 的部署宿主。

Streamlit Cloud 直接从 GitHub 部署。密钥写在应用的 Secrets 中：

```toml
OPENAI_API_KEY = "sk-..."
OPENAI_MODEL = "deepseek-chat"
```

语音与持久化是可选能力：在 Secrets 里补上上文「Beta 新增的可选配置」表中的键即可
（`VOICE_ENABLED`、讯飞三项凭证、`TURSO_DATABASE_URL`、`TURSO_AUTH_TOKEN`），
改完需要重启应用。模板见仓库根的 `.env.example`。

Streamlit 进程同时提供 `/mockstar/api/*`，Vercel 上的 Vue 通过 `frontend/vercel.json` 重写到该前缀；
数据库与语音都是**外部托管服务**，仓库里没有额外的 Web 进程，也没有本地 SQLite 文件。
Turso 或讯飞不可用时会自动降级（无历史 / 无语音），面试主流程不受影响。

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

## 团队

| 学号 | 姓名 | 分工 |
| --- | --- | --- |
| 3124004106 | 苏炜康 | 后端 / 部署 |
| 3124004092 | 何锦烨 | 测试 / 工程化 |
| 3124004087 | 陈浩良 | 前端 / 原型 / 博客 |

## 文档

| 文档 | 内容 |
| --- | --- |
| [软件需求规格说明书](docs/requirements.md) | F1–F14 功能需求、N1–N11 非功能需求、验收标准与代码对应表 |
| [Alpha 冲刺复盘](docs/alpha冲刺总结.md) | 现状盘点、现存问题、落地方案、冲刺目标、计划 vs 实际、后半段增量与博客素材 |
| [Beta Backlog](docs/backlog.md) | 冲刺中明确推迟的事项：持久化、性能、测试与仓库治理 |
| [Beta 冲刺复盘](docs/beta冲刺复盘.md) | 语音延迟排查、持久化与浏览器测试的复盘，含博客叙事线、引用句与提交索引 |
| [自动化测试操作指南](docs/自动化测试操作指南.md) | 测试同学按步骤跑全量 / 覆盖率 / 浏览器冒烟测试并截图取证 |
| [成员分工与工作量](docs/alpha冲刺成员分工.md) | S1–S13 任务的交付物、人天与占比 |
| [云端稳定性验证记录](docs/stability-check.md) | 冷启动、MCP 路径、PDF 字体、完整流程的实测数据 |
| [真实模型冒烟回归记录](docs/smoke-real-llm.md) | 真 DeepSeek 跑完整链路的脚本、判定条件与实测记录 |
| [原型后台接口约定](docs/prototype-api.md) | 后台各页数据来源、Alpha 只读实现记录与 Beta 持久化 A 计划 |
| [原型说明](prototype/README.md) | 打开方式、技术栈、演示数据边界、答辩截图与录屏清单 |
| [v0.9.0 Release 正文](docs/release-notes-v0.9.0.md) | Alpha 基线版本的发布说明 |

设计说明书（系统设计 34 页、数据库设计 24 页）见 `docs/` 下两份 PDF。
