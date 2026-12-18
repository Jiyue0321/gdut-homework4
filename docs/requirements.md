# 软件需求规格说明书

**项目名称**：面面俱到 · 模拟面试多智能体
**文档版本**：V2.0
**编写日期**：2026-11-04　**最近更新**：2026-12-13
**所属课程**：软件工程
**团队仓库**：https://github.com/Jiyue0321/gdut-homework4

---

## 1. 引言

### 1.1 编写目的

本文档依据 GB/T 8567《计算机软件文档编制规范》中软件需求规格说明的章节结构编写，
面向课程指导老师、助教与开发团队成员，用于：

1. 明确「面面俱到」模拟面试多智能体系统的功能边界与验收标准；
2. 作为迭代开发、测试用例编写与最终验收的依据；
3. 作为选题答辩中「需求分析」部分的支撑材料。

阅读对象：课程老师与助教（验收）、团队开发成员（实现）、答辩评委（评审）。

### 1.2 项目范围

本系统是一个面向**应届生与求职转行者**的在线模拟面试平台。用户粘贴个人简历与目标岗位 JD，
系统组织三类 AI 面试官（HR、技术、压力）围绕简历与岗位的能力缺口轮流提问，
对含糊回答自动追问，最后针对最弱的一题进行交叉拷问，输出带证据引用的复盘报告。

**范围内**：

- 简历与 JD 的文本录入、PDF / TXT / Markdown 导入与结构化分析
- 岗位能力模型抽取与「简历 × 岗位」缺口雷达
- 行业识别与行业定制题库（9 个行业、98 道参考题）
- 多面试官轮流提问、单轮自适应追问
- 交叉拷问与确定性评分聚合
- 复盘报告生成，Markdown 与 PDF 双格式导出
- 浏览器录音、讯飞语音听写转写与题目朗读
- 面试与逐题记录持久化，历史查询、详情、导出与删除，后台聚合统计
- Vue 前端（Vercel 主站）与 FastAPI 接口（挂载在 Streamlit 进程）
- 访问口令、请求体大小上限与按 IP 限流
- Streamlit Cloud 与 Vercel 公网部署

**范围外**（本版本不做）：硬件联动、扫描件 OCR 识别、.docx / .doc 解析、
多用户账号体系与按用户隔离的数据归属、能力成长曲线可视化。

### 1.3 术语与缩略语

| 术语 | 说明 |
| --- | --- |
| 智能体（Agent） | 由大模型驱动、承担特定角色的无状态处理单元，如「技术面试官」 |
| 编排器（Orchestrator） | 控制器，用确定性代码管理面试阶段、题量、追问与评分聚合 |
| 编排模式 | 与「智能体自由对话」相对：流程由代码掌控，模型只负责生成内容 |
| 能力模型 | 针对岗位抽取的一组能力项及其权重、要求熟练度 |
| 缺口雷达 | 岗位要求、简历自评、面试实测三组评分叠加的雷达图 |
| 行业定制 | 按岗位所属行业挑选题库参考题，让提问贴合行业语境 |
| 追问 | 针对同一考察点，对含糊或缺少依据的回答再问一次 |
| 交叉拷问 | 三位面试官从各自视角对同一道题独立打分，取中位数合并 |
| Rubric | 单题的评分要点与「优秀回答特征」 |
| MCP | Model Context Protocol，本项目用于把确定性工具以独立进程暴露给编排层 |
| VAD | 语音活动检测（本期未单独实现，由讯飞 `eos` 参数负责断句） |

### 1.4 参考文档

1. GB/T 8567-2006《计算机软件文档编制规范》
2. 课程《作业要求》，2026-10-28 发布
3. 阮一峰《Commit message 和 Change log 编写指南》
4. Streamlit 官方文档：https://docs.streamlit.io
5. Model Context Protocol Python SDK 文档

### 1.5 迭代记录

| 序号 | 日期 | 版本 | 变更说明 | 修改人 |
| --- | --- | --- | --- | --- |
| 1 | 2026-10-28 | V0.1 | 建立文档骨架，确认产品定位与范围边界 | 苏炜康 |
| 2 | 2026-10-28 | V0.3 | 补充总体描述、目标用户与运行环境 | 苏炜康 |
| 3 | 2026-10-29 | V0.8 | 完成功能需求 F1–F8 与验收标准初稿 | 苏炜康 |
| 4 | 2026-10-29 | V1.0 | 补充类图、数据字典、非功能需求 | 苏炜康 |
| 5 | 2026-10-29 | V1.1 | 依据已实现功能复核全部验收标准，删除未实现项 | 苏炜康 |
| 6 | 2026-10-30 | V1.2 | 适配腾讯文档：图表改为预渲染 PNG，类图拆分为编排图与数据模型图 | 苏炜康 |
| 7 | 2026-11-02 | V1.5 | 追加 PDF 报告导出（F9 扩充）与行业定制题库（新增 F10），题库扩至 98 题 | 苏炜康 |
| 8 | 2026-11-02 | V1.6 | 上传 PDF / TXT / MD 自动导入简历与 JD（F1 扩充） | 苏炜康 |
| 9 | 2026-11-03 |      | v1.6 验收测试与缺陷审核报告已交付，待修复 | 何锦烨 |
| 10 | 2026-11-04 | V1.7 | 依据 v1.6 验收测试报告修复 6 项缺陷：文档特殊字符与编码清洗（BUG-01）、大模型 JSON 容错与截断修复（BUG-02/04）、作答意图过滤（BUG-03）、长任务超时与重试兜底（BUG-05）、报告重复文本抑制（BUG-06）；新增需求 F11、N7、N8 | 苏炜康 |
| 11 | 2026-11-04 | V1.7.1 | 修复同一亮点被反复出题的问题（BUG-07）：出题提示携带已问清单，并对近似重复的问题自动重出一次；补充 F6 验收标准 5、7 | 苏炜康 |
| 12 | 2026-11-24 | V1.8 | Alpha 冲刺：接入 CI 与覆盖率（S3）；补充 N5 性能实测数据与未达标说明；文档版本号、日期与代码现状对齐 | 苏炜康 |
| 13 | 2026-12-01 | V1.9 | Alpha 定稿：界面按原型重构为原生 Streamlit 三视图（`ui/theme.py`、`ui/components.py`、`ui/admin.py`），删除 Vue + FastAPI 并行界面；用例更新为 205 条、覆盖率基线 86%；补充界面层与观测层在 10.2 的代码对应关系 | 苏炜康 |
| 14 | 2026-12-01 | V1.9.1 | 已答题由堆叠改为单题翻页（上一题 / 下一题，默认最新）；导出文件名改为「面面俱到_岗位_复盘报告_日期」；用例 212 条 | 苏炜康 |
| 15 | 2026-12-08 | V1.10 | Beta 功能冲刺：Vue + FastAPI 恢复为线上主站（V1.9「删除 Vue 并行界面」作废）；接入讯飞语音听写与题目朗读（F12）；Turso 持久化与历史接口（F13）；新增 Playwright 浏览器冒烟；用例 257 条、覆盖率 89% | 苏炜康 |
| 16 | 2026-12-13 | V2.0 | Beta 收口：补齐会话恢复与日志落库、批量写入、历史分页/详情/导出/删除、聚合统计（F13/F14）；新增访问口令、限流与请求体上限（N9/N10）；`/api/config` 收敛内部配置；用例 387 条、覆盖率 93%；重构模块与代码对应关系（§8.3、§10.2） | 苏炜康 |
| 17 | 2026-12-15 | V2.1 | 修复构建期口令（`VITE_SITE_GATE`）下历史详情被误判为「公开模式」的问题；浏览器用例扩至 10 条（历史统计/筛选/分页、存储降级、构建期口令、文件导入、后台标签与前进后退）；文档同步为 11 条 `slow` 默认跳过 | 苏炜康 |
| 18 | 2026-12-15 | V2.2 | 补齐后端降级分支用例：历史报告/删除的存储故障 503、报告渲染失败 502、会话恢复时读状态/读日志失败与容量满 503、删除会话清理失败；用例 396 条、覆盖率 94%，`interview_api.py` 语句覆盖率 100% | 苏炜康 |
| 19 | 2026-12-16 | V2.3 | 继续补齐 P0 自动化用例：PDF 报告渲染失败 502、MCP 子进程崩溃后重置重试与退出清理、编排器重试/交叉拷问兜底、预取出题取消与题库降级；用例 412 条、覆盖率 95% | 苏炜康 |
| 20 | 2026-12-16 | V2.4 | 补 P1 用例：限流桶触顶清理与保留条件、MCP 工具包装层全部方法的参数编码（JSON/Base64/纯文本解码）；`agent/tools.py` 与 `agent/ratelimit.py` 语句覆盖率均达 100%，用例 420 条 | 苏炜康 |
| 21 | 2026-12-16 | V2.5 | 补 P2 用例：存储重试/空状态边界、观测日志恢复与清空、JSON 截断修复边角、文档编码兜底、界面层降级渲染（复盘缺结论、导出失败、后台空分区、配置缺失）；`ui/` 全部模块与 `agent/store.py`、`agent/telemetry.py`、`agent/llm.py`、`mcp_server/document.py` 语句覆盖率 100%，用例 463 条、总覆盖率 99% | 苏炜康 |

---

## 2. 项目标志

### 2.1 产品标识

| 项目 | 内容 |
| --- | --- |
| 产品中文名 | 面面俱到 |
| 产品英文名 | MockStar |
| 一句话定位 | 让每一位求职者先被 AI 面试官「拷问」一遍，再去见真正的面试官 |
| 仓库代号 | gdut-homework4 |

### 2.2 视觉标识

- **主色**：`#2E5EAA`（沉稳蓝，象征专业与可信）
- **辅助色**：`#E8EEF7`（浅蓝底）、`#D9534F`（警示红，用于缺口提示）
- **Logo 构思**：一个由三个对话气泡围成的同心圆，三色分别代表 HR、技术、压力三位面试官，
  圆心是一个对勾，寓意「多角色交叉验证后的结论」。
- **落地要求**：Logo 需提供 PNG（512×512）与 SVG 两版，用于 PPT 封面、网页 favicon 与报告页头。
  （本版本源码中已用 emoji 🎤 作为网页图标占位。）

> **交付提示**：Logo 可用 Canva / 稿定设计 30 分钟内完成。
>
> **关于本文档中的图**：腾讯文档不支持 Mermaid 语法，因此所有图表已**预先渲染成 PNG 图片**，
> 存放在 `docs/diagrams/` 目录，直接插入腾讯文档即可。Mermaid 源文件（`.mmd`）同时保留，
> 修改后用 `docs/diagrams/README.md` 里的命令重新渲染。

---

## 3. 思维导图

### 3.1 用户旅程

![用户旅程思维导图](diagrams/01-user-journey.png)

> 源文件：`docs/diagrams/01-user-journey.mmd`

### 3.2 功能分解

![功能分解思维导图](diagrams/02-feature-tree.png)

> 源文件：`docs/diagrams/02-feature-tree.mmd`

### 3.3 技术栈

![技术栈思维导图](diagrams/03-tech-stack.png)

> 源文件：`docs/diagrams/03-tech-stack.mmd`

---

## 4. 总体描述

### 4.1 产品定位

市面上的面试练习产品大多停留在「题库 + 标准答案」：用户看题、背答案，却没有人像真实面试官一样
**抓住一个含糊点一直问下去**。真实面试的失败往往不是「不会」，而是「说不清、拿不出证据、
被追问三轮就崩」。「面面俱到」要解决的就是这个环节。

产品不是「面试题生成器」，而是一次**可复盘的模拟面试**：三位角色不同的面试官围绕你自己的简历出题，
对你的回答打分并给出证据，最后告诉你差在哪、两周内该做什么。

### 4.2 目标用户

| 用户类型 | 特征 | 核心诉求 |
| --- | --- | --- |
| 应届生（主要） | 有项目但表达不成体系，缺面试经验 | 提前暴露「讲不清楚」的项目细节 |
| 求职转行者 | 有工作经验但跨行业，简历与岗位不匹配 | 明确自己与目标岗位的能力缺口 |
| 求职者的同伴/学长 | 想帮人模拟面试但没时间 | 低成本、可重复的陪练工具 |

### 4.3 运行环境

| 项目 | 要求 |
| --- | --- |
| 客户端 | Chrome / Edge 最新版（桌面浏览器），无需安装 |
| 服务端 | Streamlit Cloud 免费实例；本地为 Windows 11 + Python 3.13.2 |
| 前端 | Vue 3 + Vite，构建产物部署在 Vercel；通过同源重写调用后端 `/api/*` |
| 依赖 | 见 `requirements.txt`：streamlit / openai / mcp / pydantic / plotly / python-dotenv / reportlab / pdfplumber / requests / websockets / pytest / pytest-cov；浏览器冒烟测试另见 `requirements-browser.txt` |
| 外部服务 | 大模型（OpenAI 兼容）、Turso（可选持久化）、讯飞语音听写（可选语音） |
| 大模型 | 任意 OpenAI 兼容接口，默认 DeepSeek `deepseek-chat` |
| 网络 | 需要访问大模型 API |

### 4.4 设计与实现约束

1. **流程必须可复现**：阶段流转、题量上限、追问次数、评分聚合由确定性代码控制，
   不能交给模型自由发挥，否则演示与测试都不可控。
2. **评分的确定性**：模型只产出 rubric 与各维度分，加权、裁剪、交叉合并由 `mcp_server/rubric.py` 完成。
3. **密钥安全**：API Key 只存放在 `.env`（本地）或 Streamlit Secrets（云端），
   不得出现在仓库、日志、界面回显中。
4. **持久化可降级**：面试与逐题记录写入 Turso（libSQL over HTTPS）；未配置时退回进程内存储，
   面试主流程不受影响。会话状态按需落库，进程重启后可从持久化状态恢复。
5. **工具层可降级**：MCP 子进程在云端若不可用，可切换到进程内直调，功能不变。
6. **语音可插拔**：面试引擎与界面只传递字符串；语音识别通过 `ASR` Protocol 装配，
   未配置凭证时自动退回空实现，前端隐藏语音按钮。
7. **导出同源**：Markdown 与 PDF 都从同一份 `report_data` 渲染，不重复计算评分，
   三处（页面、Markdown、PDF）的分数与结论必须一致。
8. **题库只做参考不做兜底**：面试官自主生成问题，题库按行业提供同风格参考题；
   题库抽题失败时静默降级，不阻塞面试。
9. **公开部署最小防护**：可选访问口令统一保护 `/api/*`，JSON 请求体有总大小上限，
   按客户端 IP 做令牌桶限流；所有失败都返回可读中文提示，不泄露堆栈。

### 4.5 假设与依赖

- 假设用户提供真实、可读的简历与 JD 文本（≥ 100 字）；
- 假设大模型接口可用且配额充足；不可用时系统给出中文错误提示，不崩溃；
- 依赖 Streamlit Cloud 的可用性；冷启动可能耗时 30 秒左右。

---

## 5. 功能需求

编号规则：`F` 为功能需求，`N` 为非功能需求。每条需求均给出**可测试的验收标准**，
且都能在演示中对应到具体界面。

### 5.1 前端（界面）功能

#### F1 面试录入页

- **描述**：用户粘贴简历与岗位 JD，或直接上传 PDF / TXT / Markdown 文件自动导入；
  填写岗位名称并选择目标行业；提供「填入示例简历 / 示例 JD」按钮，便于演示与快速试用。
- **输入**：简历文本（多行）、JD 文本（多行）、岗位名称（单行，可空，空则默认为「目标岗位」）、
  目标行业（下拉选择，默认「自动」）、简历与 JD 文件（可选，PDF / TXT / MD，≤ 10 MB）。
- **输出**：进入面试分析流程。
- **验收标准**：
  1. 简历或 JD 任一为空时，「开始面试」按钮**不显示**，并提示「填写简历和 JD 后即可开始面试」。
  2. 点击「填入示例简历」后，简历文本框内容包含「广东工业大学」。
  3. 点击「填入示例 JD」后，JD 文本框内容包含「后端开发实习生」。
  4. 简历与 JD 均非空时显示「开始面试」按钮。
  5. 行业下拉首项为「自动」，其后为题库支持的 8 个行业，末项为「通用」；
     选择结果随会话保存，并出现在报告页与导出文件中。
  6. 上传 PDF 后，文字被抽取并回填到对应文本框，页面提示「已从 X 导入 N 个字符」；
     导入后仍可手动修改，修改结果用于本次面试。
  7. PDF 无文字层（扫描件）、文件损坏或超过 10 MB 时，页面显示中文错误提示，文本框内容不被覆盖。
  8. 同一文件在一次会话中只解析一次，避免重复调用工具；更换文件后重新解析。
  9. 文件含不可见字符（零宽空格、BOM、方向控制符）、全角空格或混合换行时，抽取结果自动清洗：
     不可见字符被剔除、连续空白压缩、连续空行最多保留一个空行，不影响后续分析与向量化。
  10. 文本文件编码为 UTF-8 / UTF-8-SIG / GB18030 / UTF-16 时均可正确解码；
     以上均失败时使用字符集检测兜底识别。

#### F2 面试进行页

- **描述**：以对话形式逐题展示面试官提问、用户作答与上一题评分，顶部显示进度条。
- **输入**：每轮一段回答文本。
- **输出**：下一题或进入复盘。
- **验收标准**：
  1. 顶部进度条显示「进度 x/y 题」，x 为已答题数，y 为计划题数。
  2. 当前题目上方显示面试官身份（HR 面试官 / 技术面试官 / 压力面试官），追问时标注「（追问）」。
  3. 每道已答题可展开查看「依据」与「评语」。
  4. 当前题可展开「本题考察什么」，显示考察能力、评分要点与优秀回答特征。
  5. 回答为空时提交，提示「回答不能为空」，不推进流程；回答少于 8 字时提示「回答太短」，同样不推进。
  6. 提交内容被判定为「系统反馈 / 测试吐槽」时（见 F11），提示用户重新作答，不打分、不推进。
  7. 出题失败导致当前无题可答时，页面显示失败原因与「重试当前步骤」按钮，不出现永久「请稍候」。
  8. 已答题默认只展示最新一题，通过「上一题 / 下一题」翻页查看，进度显示「第 x / y 题」；
     新答完一题后自动跳到最新一题，翻页时保持当前页。

#### F3 复盘报告页

- **描述**：展示加权总分、雷达图、交叉拷问、优势、待改进、行动清单、参考答案示范与预警。
- **输入**：面试会话数据。
- **输出**：可视化报告。
- **验收标准**：
  1. 顶部显示「加权总分 x / 5」「面试用时题数」「结论」三个指标卡。
  2. 雷达图包含「岗位要求」「简历自评」「面试实测」三条曲线，量程 0–5。
  3. 交叉拷问区域显示三位面试官各自的得分与评语，以及「综合中位数」。
  4. 报告页包含「你的优势」「待改进」「行动清单」三个分区。
  5. 存在面试实测低于 2.5 的能力时，显示「需要优先补强的能力」预警。
  6. 目标行业非「通用」时，指标卡下方显示「目标行业：…」说明。
  7. 同时提供「下载复盘报告（Markdown）」与「下载复盘报告（PDF）」两个按钮。
  8. 点击「再面一次」可清空会话并回到录入页。
  9. 复盘文字结论生成失败（模型超时或输出异常）时，页面仍显示总分、雷达图与逐题评分，
     并以中文说明「文字结论尚未生成」，同时提供「重新生成复盘结论」按钮；点击后不重开面试。
  10. 报告文本不含模型幻觉产生的重复句；同一句话重复超过 3 次的片段只保留首次出现。

### 5.2 后端（智能体与工具）功能

#### F4 简历分析与岗位建模

- **描述**：简历 → 结构化事实（概要、技能、项目、亮点、疑点）；岗位 JD + 简历 → 能力模型
  （3–7 项能力，含权重与要求/现有熟练度）。
- **输入**：简历文本、JD 文本、岗位名称。
- **输出**：`ResumeProfile`、`CompetencyModel`（JSON，经 Pydantic 校验）。
- **验收标准**：
  1. 能力模型包含 3–7 项能力，权重之和归一为 1（误差 < 0.01）。
  2. 简历结构化结果中的亮点只包含有量化或结果验证的内容（提示词约束，人工抽检）。
  3. 模型输出不合法时，系统先做容错解析（剥离 Markdown 代码块与寒暄前缀、截取 JSON、
     补全被截断的字符串与括号），仍失败则回喂错误重试一次，再失败给出中文错误提示。
  4. 首轮分析（体检 + 简历 + 岗位）在正常网络下 ≤ 20 秒。

#### F5 缺口雷达计算

- **描述**：比对岗位要求熟练度与简历自评熟练度，计算每项缺口并排序。
- **输入**：能力模型。
- **输出**：雷达图数据（每项能力的 required / resume / weight）与缺口表（gap、优先级）。
- **验收标准**：
  1. 缺口 = 要求熟练度 − 简历熟练度，仅保留正值。
  2. 缺口 ≥ 2 标记为「高」，否则为「中」；缺口表按缺口降序排列。
  3. 所有评分被裁剪到 0–5 区间。

#### F6 多面试官提问与自适应追问

- **描述**：按计划依次由 HR、技术、压力面试官出题；面试官在一次模型调用中同时完成
  「给上一题打分」与「出下一题」；当上一题回答含糊或缺乏依据时，允许对同一考察点追问一次。
- **输入**：面试计划（slot 列表）、简历结构化事实、上一轮问答、目标行业与同行业参考题。
- **输出**：单题评分（`AnswerScore`）与下一题（`Question`）。
- **验收标准**：
  1. 默认计划 6 题，面试官按 HR → 技术 → 压力循环分配。
  2. 计划优先安排缺口最大的能力。
  3. 第一题不产生评分；最后一题不再产生新题。
  4. 每个考察点最多追问 1 次；追问后题号不前进。
  5. 每轮（打分 + 出题）只调用大模型 1 次；仅当新题与已问题重合（二元组重叠度 ≥ 0.6）时，
     携「已问清单」重出一次，仍重复则取重复度较低的一版继续，不中断面试。
  6. 每轮出题附带当前行业的 2 道参考题（见 F10），题量可配置为 0 关闭。
  7. 同一面试官在多轮中不重复考察同一能力（BUG-07）；出题前把已问题目清单写入提示词，
     禁止换个说法重复同一件事。

#### F7 交叉拷问

- **描述**：面试结束后，取出得分最低的一题，由三位面试官分别从各自视角独立打分，取中位数合并。
- **输入**：最弱一题的问题与回答。
- **输出**：`CrossExam`（三份 `AnswerScore` + 合并分）。
- **验收标准**：
  1. 交叉拷问对同一道题产生 3 份独立评分，分别标注 HR / 技术 / 压力视角。
  2. 合并分为三人中位数，且落在 0–5。
  3. 可配置关闭交叉拷问（`InterviewConfig.run_cross_exam=False`）。

#### F8 评分聚合与报告生成

- **描述**：按能力聚合逐题得分，计算加权总分与结论；由报告智能体基于结构化数据生成
  优势、待改进、行动清单与参考答案示范。
- **输入**：逐题记录、能力权重、聚合结果。
- **输出**：`report_data` 字典与自然语言复盘。
- **验收标准**：
  1. 加权总分 = Σ(能力均分 × 归一权重)，结果四舍五入保留 1 位小数。
  2. 总分 ≥ 4.0 判定「表现出色」，≥ 3.0「基本达标」，≥ 2.0「存在明显缺口」，否则「差距较大」。
  3. 行动清单恰好 3 条，且每条为两周内可执行的动作。
  4. 报告的加权总分、能力得分、结论与 `aggregate_scores` 工具的计算结果完全一致。

#### F9 报告导出（Markdown + PDF）

- **描述**：页面提供 Markdown 与 PDF 两种下载；工具层支持将两种格式写入 `workspace/` 沙箱目录。
  两种格式都从同一份 `report_data` 渲染，不重新计算评分。
- **输入**：报告数据。
- **输出**：`.md` 或 `.pdf` 文件。
- **验收标准**：
  1. 下载文件名为「面面俱到_<岗位>_复盘报告_<YYYYMMDD>.md / .pdf」，Markdown 编码为 UTF-8；
     岗位名中的 `/ : * ? " < > |` 等非法字符被清洗，岗位为空时回退「目标岗位」。
  2. Markdown 与 PDF 内容均包含：目标行业（非通用时）、总分、能力得分表、逐题回顾、
     交叉拷问表、优势、待改进、行动清单、参考答案。
  3. PDF 为 A4 版式，中文字形正常显示（优先嵌入本机中文字体，缺字体时回退 CID 字体）。
  4. PDF 生成时间以「生成时间：…」落款，且不影响评分数字。
  5. 沙箱写入仅允许 `.md` / `.markdown` / `.txt` / `.pdf`，越界路径或错误扩展名被拒绝。
  6. 同一 `report_data` 下，PDF 中的总分与能力得分与页面、Markdown 完全一致。

#### F10 行业识别与行业定制题库

- **描述**：题库为每道题标注行业标签。系统按用户选择（或从 JD 关键词自动识别）确定目标行业，
  在该行业的题目与本角色题目中抽取参考题，注入面试官提示词；面试官据此生成贴合行业语境的问题。
- **输入**：JD 文本、目标行业（自动 / 手动指定）、当前考察能力、面试官角色。
- **输出**：2 道同行业参考题（可配置为 0 关闭）。
- **验收标准**：
  1. 题库共 98 题，覆盖 9 个行业（通用 + 8 个行业），每个行业都同时具备 HR / 技术 / 压力三类题。
  2. 行业选择为「自动」时，JD 含「后端 / Java / MySQL」等关键词判为「互联网后端」，
     含「React / Vue / 前端」判为「互联网前端」，无命中则判为「通用」。
  3. 手动指定行业时优先于自动识别。
  4. 抽题结果只包含通用题与目标行业题；目标行业题不足时用通用题补足到要求数量。
  5. 面试官提示词中出现「同行业参考题」小节；`bank_questions_per_slot=0` 时该小节显示「（无，自行设计问题）」。
  6. 抽题或行业识别异常时静默降级为空参考题，面试流程不中断。

#### F11 作答意图过滤

- **描述**：在提交打分前对用户输入做轻量规则判定，区分「真实面试回答」与「系统反馈 / 测试吐槽 / 误触」，
  后者不打分、不推进状态机，直接提示用户重新作答。
- **输入**：用户提交的回答文本。
- **输出**：`IntentVerdict`（是否可评分 + 中文提示）。
- **验收标准**：
  1. 文本命中 2 个及以上系统反馈关键词（报错、异常、堆栈、崩溃、转圈、JSONDecodeError、API Key 等），
     或符合「这是报错 / 系统卡住 / 单独测试」等句式时，判定为无效回答。
  2. 判定为无效时返回中文提示，说明该内容像是在反馈系统问题，不计入评分、不推进题号、不生成复盘。
  3. 正常面试回答（即使恰好包含 1 个「bug」等关键词）仍被判定为有效，不误伤正常作答。
  4. 判定为纯规则实现，不调用大模型，单次判定耗时 < 5 ms。

#### F12 语音作答与题目朗读

- **描述**：面试进行页提供「语音作答」：浏览器录音后在本地重采样为 16 kHz / 16 bit / 单声道 PCM，
  提交到 `POST /api/asr` 由讯飞语音听写转成文字并回填回答框；同时提供「朗读题目」，
  用浏览器 TTS 朗读当前题目。
- **输入**：浏览器麦克风音频（≤ 180 秒）、当前题目文本。
- **输出**：识别文本、语音播放。
- **验收标准**：
  1. 点击「语音作答」后请求麦克风权限并开始计时；再次点击结束录音并自动转写。
  2. 录完的音频不再按实时速度回放：30 秒以内的回答在正常网络下 **≤ 3 秒**返回文本。
  3. 识别失败时显示中文提示（未启用 / 未配置 / 音频过长 / 鉴权失败），录音不丢失、可重新提交。
  4. 未配置语音凭证时 `/api/asr` 返回 503，前端不显示语音按钮。
  5. 非二进制请求体返回 415；空音频或超过 180 秒返回 422。
  6. 浏览器不支持 TTS 时不显示「朗读题目」；支持时可开始与停止朗读。
  7. 语音识别只发生在提交前，识别文本进入回答框后仍可手动修改。

#### F13 面试记录持久化与历史

- **描述**：面试摘要、逐题问答、完整会话状态与模型/工具调用日志写入持久化存储；
  提供历史列表、详情、报告导出与删除接口。未配置 Turso 时退回进程内存储，功能降级但不报错。
- **输入**：面试会话、历史查询参数。
- **输出**：历史分页列表、单场详情、Markdown / PDF 报告、删除结果。
- **验收标准**：
  1. 配置 Turso 后，完成或进行中的面试都能在 `GET /api/history` 中查到，按开始时间倒序。
  2. 列表支持 `limit` / `offset` / `industry` / `phase`，响应包含 `total`；最多可翻完全部记录。
  3. `GET /api/history/{id}` 返回摘要、逐题 `question/answer/score/is_followup`、
     `metrics` 与 `logs`；不存在的 ID 返回 404。
  4. `GET /api/history/{id}/report/{format}` 不依赖内存会话，进程重启后仍可导出；
     没有报告返回 409，渲染失败返回 502。
  5. `DELETE /api/history/{id}` 同时清理摘要、答案、会话状态与日志；删除后列表与详情都不再返回。
  6. 存储故障时读接口返回 503 与可读中文提示；写入失败时面试继续，快照带 `storage_warning`。
  7. 每次作答只写入本轮新增的答案，HTTP 请求数不随历史轮次线性增长；失败不推进已写轮次计数。
  8. 会话过期或进程重启后，凭同一 ID 仍可继续作答与导出报告。
  9. 未配置 `TURSO_*` 时 `storage="none"`，历史为空，面试主流程不受影响。

#### F14 后台聚合与配置暴露面

- **描述**：后台展示跨会话的会话总数、完成率、平均总分与近 7 天趋势；
  前台配置接口只返回渲染必需字段，Prompt 模板与行业关键词移到受保护的内部接口。
- **输入**：统计窗口天数、配置读取请求。
- **输出**：`GET /api/stats` 聚合结果、`GET /api/config` 前台配置、`GET /api/admin/config` 内部资产。
- **验收标准**：
  1. `/api/stats?days=7` 返回 `total`、`completed`、`completion_rate`、`average_score`、
     `by_phase`、`by_day`（连续日期补零）与 `window_days`，数值与手算一致。
  2. 完成口径与面试状态机一致：阶段为 `report` 或 `done` 视为完成。
  3. `/api/config` 不再包含 `prompts` 与 `industry_keywords`。
  4. `/api/admin/config` 返回 Prompt 模板与行业关键词，并受访问口令保护。
  5. 存储故障时统计接口返回 503，不返回堆栈。

### 5.3 非功能需求

#### N1 大模型配置可切换

- 支持 DeepSeek / 通义千问 / 智谱 GLM 三家 OpenAI 兼容服务，通过 `OPENAI_BASE_URL`、
  `OPENAI_API_KEY`、`OPENAI_MODEL` 切换，代码零改动。
- 配置读取优先级：Streamlit Secrets（云端）> 环境变量（本地）。
- **验收**：未配置 Key 时，页面显示「未配置大模型 API Key…」并停止，不抛异常堆栈。

#### N2 工具层可切换

- 通过 `USE_MCP` 配置在「MCP 子进程」与「进程内直调」之间切换，两者结果一致。
- **验收**：同一输入下 `MCPTools` 与 `LocalTools` 输出的缺口表一致（`tests/integration/test_mcp_server.py`）。

#### N3 失败降级与错误提示

- 模型鉴权失败 → 「大模型鉴权失败：请检查 API Key 是否正确、是否还有额度」；
- 超时 → 「大模型响应超时，请稍后重试」；
- 工具异常 → 「工具服务出错：…」。
- **验收**：上述三类错误均在界面以中文提示呈现，且页面不崩溃、可重新开始。

#### N4 质量保证

- 单元测试覆盖评分聚合、题库抽题与行业识别、工具函数、状态机、提示构建、语音分帧与存储 pipeline；
- 集成测试用脚本化假模型跑完整面试，并使用 golden 快照校验报告格式；
- 界面流程使用 Streamlit `AppTest` 端到端验证；Vue 主流程另有 10 条 Playwright 浏览器用例（`slow`，默认跳过）。
- **验收**：`pytest` 全绿，`slow` 用例默认跳过；PDF 导出测试断言文件头为 `%PDF-` 且以 `%%EOF` 结尾；
  `push` 与 `pull_request` 到 `main` 时由 GitHub Actions 自动执行同一套测试
  （`.github/workflows/ci.yml`），语句覆盖率不低于基线 **99%**（463 条默认用例，3493 条语句，未覆盖 36 条）。
  测试通过 `tests/conftest.py` 的自动 fixture 使用内存存储与假 ASR，CI 不连接真实 Turso 或讯飞。

#### N5 性能

- 单题「打分 + 出题」≤ 3 秒（正常网络，DeepSeek）；首次分析 ≤ 20 秒。
- **验收**：演示时抽查 3 题的平均耗时。

> **Alpha 实测（2026-11-24，云端，`deepseek-chat`）**：首轮分析 **8 秒**（达标）；
> 单题 **3.0–3.8 秒**，6 次测次中仅 1 次落在 3.0 秒边界，中位数 3.5 秒 —— **未达标**。
>
> 相对优化前的 5–9 秒已下降约 50%，做法是拆分打分与出题为并行调用、作答期间预取下一题。
> 剩余差距来自「打分」这一次模型调用本身的响应时间（1.6–3 秒），代码层无压缩空间。
> **本目标值不做调整**，实测数据与根因分析见 `docs/stability-check.md` §3 V5。

#### N6 安全

- API Key 不入库、不写日志、不回显；
- 报告导出（Markdown 与 PDF）限制在 `workspace/` 沙箱内，拒绝路径穿越；
- PDF 渲染对用户文本做 HTML 转义，避免迷你标记注入。
- **验收**：仓库中 grep 不到任何密钥；`resolve_safe("../../etc/passwd")` 抛 `SandboxError`；
  正文含 `<b>` 或 `&` 的回答也能正常生成 PDF。

#### N7 大模型输出健壮性

- JSON 输出必须容错：解析前依次尝试「原文 → 剥离代码块 → 截取首尾括号 → 补全截断结构」，
  覆盖模型带 Markdown 代码块、输出寒暄前缀、因 max_tokens 截断丢失闭合符号等情形。
- 请求参数：`response_format={"type":"json_object"}`、`stream=False`；生成类调用
  `max_tokens` 不低于 1024，面试官与报告调用为 2048；
  报告生成额外设置 `frequency_penalty=0.6`、`presence_penalty=0.4` 抑制重复。
- **验收**：截断到只剩部分字符串的 JSON 能被修复并通过校验；无法修复时回喂错误重试一次后给出中文提示。

#### N8 长任务超时与重试兜底

- 大模型调用统一设置超时（默认 60 秒），超时映射为「大模型响应超时，请稍后重试」。
- 复盘生成、出题等长任务失败时，确定性结果（评分、雷达图）仍可展示；
  界面提供「重试当前步骤 / 重新生成复盘结论」按钮，由 `Orchestrator.retry` 从当前阶段重试，
  无需用户重开面试。
- **验收**：复盘智能体抛错后，报告页仍显示总分与雷达图，并出现重试按钮；点击后重新生成文字结论。

#### N9 访问控制

- 通过 `API_ACCESS_TOKEN` 启用部署级访问口令；启用后所有 `/api/*` 请求必须携带
  `X-API-Token` 或 `Authorization: Bearer <token>`，`/api/questions` 作为公开元数据除外。
- 口令比较使用常量时间比较，避免时序侧信道；未配置口令时保持开放，便于本地开发。
- **验收**：配置口令后，未带凭证访问 `/api/history` 返回 401 并带 `WWW-Authenticate: Bearer`；
  携带正确凭证返回 200；`/api/questions` 不受影响。Vue 通过构建期 `VITE_SITE_GATE` 自动附带请求头。
- **边界**：这是「部署级单口令」，不是多用户账号体系；持有口令的客户端视为同一使用者。

#### N10 资源与配额治理

- 所有 `/api/*` 的 `POST/PUT/PATCH` 请求体总大小上限为 **12 MB**，超限返回 413。
- 按客户端 IP 维护令牌桶：默认 **120 次/分钟**、突发 **40**，可用
  `API_RATE_LIMIT_PER_MINUTE` / `API_RATE_LIMIT_BURST` 调整，`<=0` 关闭。
  语音识别与文档解析按 2 个令牌计费，`/api/questions` 不占配额。
- **验收**：超过 12 MB 的 JSON 返回 413；短时间连续请求触发 429 并带 `Retry-After`。
- **边界**：限流按进程内 IP 计数，多 worker 或反向代理后各自独立，生产环境应由网关/CDN 承担。

#### N11 会话恢复与可观测性持久化

- 会话的可序列化状态随每题落库，内存未命中时按 ID 恢复编排器、模型客户端与工具。
- 进程达到 `MAX_SESSIONS` 时按最近使用时间淘汰空闲会话，而不是直接拒绝；被淘汰会话仍可恢复。
- 模型与工具调用日志持久化到 `session_logs`，重启后详情接口仍能返回调用次数、失败数与事件。
- **验收**：清空内存会话后用同一 ID 继续作答；重启后 `/api/history/{id}` 仍返回 `metrics` 与 `logs`；
  上限设为 1 时新建会话淘汰旧空闲会话而不是 503。

---

## 6. 外部接口需求

### 6.1 用户界面

桌面浏览器访问，无账号登录。线上提供两套等价界面：**Vue（Vercel 主站）** 与
**Streamlit（Streamlit Cloud，同时挂载 FastAPI 后端）**。两套界面都分为三个视图：
「前台应用」「后台管理」「交互与规则说明」；前台按「录入页 → 面试进行页 → 复盘报告页」
三个状态推进，后台为数据概览、题库管理、系统配置与运行日志。Vue 通过同源重写调用
`/api/*`，不直接跨域访问后端。配置访问口令后，前端需在请求头携带凭证。

### 6.2 软件接口

#### 6.2.1 大模型接口

- 协议：HTTPS，OpenAI Chat Completions 兼容；
- 模式：`response_format={"type": "json_object"}` 强制 JSON 输出，`stream=False`；
- 超时：60 秒；失败重试 1 次（解析或校验失败时回喂错误）；
- 解析：带容错补全（见 N7），不因单次输出不完美中断面试。

#### 6.2.2 MCP 工具接口

- 传输：stdio；启动命令 `python -m mcp_server.interview_server`；
- 工具清单：

| 工具名 | 作用 |
| --- | --- |
| `check_resume_quality` | 简历体检（板块完整性、量化成果） |
| `match_competencies` | 能力匹配与缺口计算 |
| `pick_questions` | 按能力、角色与行业抽取题库题目 |
| `list_competencies` | 列出题库覆盖的能力 |
| `list_industries` | 列出题库支持的行业 |
| `detect_industry` | 按关键词识别 JD 所属行业 |
| `extract_document` | 抽取上传的 PDF / TXT / MD 文字 |
| `aggregate_scores` | 加权评分聚合与预警 |
| `merge_cross_exam` | 交叉拷问中位数合并 |
| `render_report_md` | 渲染 Markdown 报告 |
| `render_report_pdf` | 渲染 PDF 报告（base64 返回） |
| `export_report` | 报告写入 workspace 沙箱（Markdown） |
| `export_report_pdf` | PDF 报告写入 workspace 沙箱 |
| `get_current_time` | 当前时间 |

#### 6.2.3 语音接口

- 识别：`POST /api/asr`，请求体为 16 kHz / 16 bit / 单声道 PCM（40 ms 一帧，1280 字节，
  最长 180 秒；超过讯飞单次 60 秒上限时服务端分段识别再拼接）；服务端通过 WSS 调用
  讯飞语音听写（流式版），返回识别文本。
- 朗读：浏览器 Web Speech API（TTS），不经过服务端。
- 装配：`ASR` / `TTS` 仍是可替换的 Protocol；未配置凭证时装配 `NoopASR`，
  接口返回 503，前端隐藏语音按钮。
- **验收**：`python scripts/smoke_asr.py --file sample.pcm` 能返回文本；
  已录完的音频不按实时速度回放，30 秒以内回答转写 ≤ 3 秒。

### 6.3 通信接口

客户端与服务端之间为普通 HTTP 请求—响应，无长连接；服务端在语音识别时会主动建立
到讯飞语音听写服务的 WSS 连接，音频发送完毕后统一收取结果，连接不跨请求复用。

---

## 7. 数据描述

### 7.1 静态数据

**题库**（`data/question_bank.json`）：98 道题，HR 27 道、技术 45 道、压力 26 道，
覆盖 10 类能力标签：岗位动机、沟通表达、团队协作、抗压能力、学习能力、技术深度、
工程实践、系统设计、问题解决、数据意识。

每题另带一个行业标签，共 9 个行业：通用（30 道）、互联网后端（10）、互联网前端（9）、
人工智能（11）、数据分析（8）、软件测试（8）、嵌入式（8）、产品运营（6）、金融科技（8）。
每个行业都同时具备 HR / 技术 / 压力三类题。

### 7.2 动态数据

面试进行中的 `InterviewSession` 仍驻留进程内存以支撑低延迟作答，但可序列化部分会同时落库：

| 存储 | 内容 | 配置缺失时 |
| --- | --- | --- |
| `interviews` | 摘要：岗位、行业、阶段、进度、总分、结论、起止时间 | 退回 `MemoryStore` |
| `answers` | 逐题问答、评分、是否追问 | 同上 |
| `session_states` | 完整会话状态（题单、轮次、报告数据），用于重启恢复 | 同上 |
| `session_logs` | 模型/工具调用摘要与事件 | 同上 |

存储后端为 Turso（libSQL over HTTPS，`POST /v2/pipeline`），首次写入自动建表。
导出的 Markdown / PDF 仍写入 `workspace/` 沙箱。

### 7.3 数据字典

| 数据项 | 类型 | 说明 | 约束 |
| --- | --- | --- | --- |
| `resume_text` | str | 简历原文 | 非空才能开始 |
| `jd_text` | str | 岗位 JD 原文 | 非空才能开始 |
| `role_title` | str | 岗位名称 | 空则默认「目标岗位」 |
| `ResumeProfile.summary` | str | 候选人背景概述 | — |
| `ResumeProfile.highlights` | list[str] | 有量化结果的亮点 | — |
| `ResumeProfile.concerns` | list[str] | 含糊/可疑点 | — |
| `Competency.name` | str | 能力名称 | 3–7 项 |
| `Competency.weight` | float | 相对权重 | ≥ 0，代码归一 |
| `Competency.required_level` | int | 岗位要求熟练度 | 0–5 |
| `Competency.resume_level` | int | 简历自评熟练度 | 0–5 |
| `Slot.agent` | enum | 面试官角色 | hr / tech / pressure |
| `Question.text` | str | 题目正文 | — |
| `Question.rubric` | Rubric | 评分要点 | criteria 2–4 条 |
| `AnswerScore.overall` | int | 单题综合分 | 0–5 |
| `AnswerScore.dimensions` | dict[str,int] | 分维度得分 | 值 0–5 |
| `AnswerScore.evidence` | str | 回答原文摘录 | — |
| `Turn.is_followup` | bool | 该题是否为追问 | — |
| `Phase` | enum | 面试阶段 | idle → … → done |
| `report_data.overall_score` | float | 加权总分 | 0–5，1 位小数 |
| `report_data.verdict` | str | 结论 | 由总分阈值决定 |
| `InterviewSession.industry` | str | 目标行业 | 自动识别或手动指定 |
| `InterviewConfig.industry` | str | 行业配置 | `自动` / 具体行业 |
| `InterviewConfig.bank_questions_per_slot` | int | 每轮参考题数 | ≥ 0，默认 2 |
| `IntentVerdict.valid` | bool | 输入是否为可评分回答 | 由规则判定 |
| `Question.industry`（题库） | str | 题目的行业标签 | 必须在 `industries` 列表内 |
| `interview.id` | UUID | 面试会话标识 | 全局唯一 |
| `interview.phase` | str | 持久化阶段 | 与 `Phase` 枚举一致 |
| `answer.slot_index` | int | 题目在计划中的下标 | ≥ 0 |
| `answer.is_followup` | bool | 是否为追问 | — |
| `answer.score` | JSON | 单题评分 | 0–5，含维度与依据 |
| `session_state` | JSON | 可恢复的会话快照 | 不含 `prefetched` 等运行时字段 |
| `session_log.summary` | JSON | 模型/工具调用计数与耗时 | — |
| `access.token` | str | 访问口令（仅环境变量） | 不入库、不写日志、不回显 |

---

## 8. 类图与模块设计

### 8.1 类图

面试系统的类图按职责拆成两张：一张是**编排与智能体协作**（谁调用谁），
一张是**数据模型**（会话里存了什么）。这样在腾讯文档里插入后字号仍然可读。

#### 8.1.1 编排与智能体协作

![编排与智能体类图](diagrams/04a-class-orchestration.png)

> 源文件：`docs/diagrams/04a-class-orchestration.mmd`
>
> 读图要点：`Orchestrator` 依赖两个抽象——`ChatProvider`（大模型）与 `ToolProvider`（确定性工具），
> 因此换模型或换 MCP/本地工具都不影响编排逻辑；五类无状态智能体
> （`ResumeAnalyst` / `JDAnalyst` / `InterviewerAgent` / `Evaluator` / `ReportWriter`）
> 用虚线（依赖）连向编排器，表示它们是被调用的无状态函数，彼此不通信。
> 其中 `InterviewerAgent` 用同一个模块承载 HR、技术、压力三种角色，角色差异由构造参数与提示词决定。

#### 8.1.2 数据模型

![数据模型类图](diagrams/04b-class-data.png)

> 源文件：`docs/diagrams/04b-class-data.mmd`
>
> 实心菱形（组合）表示整体与部分同生共死：会话结束时，其下的计划、轮次、交叉拷问一并丢弃。

### 8.2 面试状态机

![面试状态机](diagrams/05-state-machine.png)

> 源文件：`docs/diagrams/05-state-machine.mmd`
>
> `INTERVIEW` 自环表示「未到题量上限就继续出题」；题量由 `InterviewConfig.max_questions` 控制（默认 6），
> 追问不推进阶段。

### 8.3 模块划分

| 模块 | 职责 | 关键文件 |
| --- | --- | --- |
| 编排层 | 状态机、计划、追问控制、评分聚合调用 | `agent/orchestrator.py` |
| 智能体层 | 简历、岗位、三类面试官、评估、报告 | `agent/agents/*.py`、`agent/prompts/` |
| 模型层 | JSON 结构化输出与校验重试 | `agent/llm.py` |
| 工具层 | 确定性工具与 MCP 客户端 | `agent/tools.py`、`agent/mcp_client.py` |
| 工具服务 | 评分、题库、行业识别、报告渲染（Markdown/PDF）、沙箱 | `mcp_server/*.py` |
| 界面层 | 三视图路由、录入 / 面试 / 报告 / 后台 / 规则页面、设计令牌与 HTML 组件 | `app.py`、`ui/shell.py`、`ui/front.py`、`ui/interview.py`、`ui/report.py`、`ui/admin.py`、`ui/rules.py`、`ui/theme.py`、`ui/components.py` |
| 观测层 | 会话级模型 / 工具调用计数、耗时与失败标记（只读、透传，可落库） | `agent/telemetry.py` |
| 接口层 | FastAPI 路由、会话管理、恢复、鉴权、限流、请求体上限 | `interview_api.py` |
| 持久化层 | Turso / 内存 / 空实现三档存储，摘要、答案、状态与日志读写 | `agent/store.py`、`agent/persistence.py` |
| 语音层 | 讯飞语音听写装配与推流、空实现降级 | `agent/asr_xfyun.py`、`agent/voice.py` |
| 安全治理 | 访问口令、令牌桶限流 | `agent/config.py`、`agent/ratelimit.py` |
| 前端层 | Vue 三视图、录音与朗读、后台历史与配置 | `frontend/src/` |
| 测试层 | 单元、集成、界面端到端、浏览器冒烟 | `tests/` |
| 文档层 | 需求、架构、演示脚本 | `docs/` |

---

## 9. 验收标准汇总（演示清单）

答辩现场按下表逐项演示，每项均可在 3 分钟内点到：

| 编号 | 演示动作 | 预期结果 |
| --- | --- | --- |
| A1 | 打开录入页，不填任何内容 | 无「开始面试」按钮，显示提示 |
| A2 | 点击「填入示例简历 / 示例 JD」 | 两个文本框被填充 |
| A2b | 上传简历 PDF | 文本被抽取并回填到简历文本框，提示导入字符数 |
| A3 | 行业下拉选择「金融科技」，点击「开始面试」 | 20 秒内进入面试页，第一位面试官针对金融科技语境提问 |
| A4 | 连续作答 6 题 | 进度条推进，每题可展开评分与依据 |
| A5 | 某一题故意答得含糊 | 该题被追问一次（标「（追问）」），题号不前进 |
| A6 | 面试结束 | 进入复盘报告页，显示总分与三条曲线雷达图 |
| A7 | 查看交叉拷问 | 三位面试官得分 + 综合中位数 |
| A8 | 展开「在页面上查看完整报告」 | 报告中包含目标行业、交叉拷问表与行动清单 |
| A9 | 点击下载 Markdown | 得到 UTF-8 的 `.md` 文件 |
| A10 | 点击下载 PDF | 得到 A4 中文 `.pdf` 文件，分数与页面一致 |
| A11 | 点击「再面一次」 | 回到录入页 |
| A12 | 故意使用错误 API Key 启动 | 显示中文鉴权错误，页面不崩溃 |
| A13 | 点击「语音作答」录一段 10–20 秒回答 | 按钮显示计时，松手后 3 秒内识别文本回填回答框 |
| A14 | 点击「朗读题目」 | 浏览器朗读当前题目，按钮切换为「停止朗读」 |
| A15 | 作答两题后刷新或重启服务，用同一会话 ID 继续 | 题目、轮次与已答内容仍在，可继续作答 |
| A16 | 打开后台「数据概览」并刷新历史 | 最近面试记录来自持久化存储，按开始时间倒序 |
| A17 | 配置 `API_ACCESS_TOKEN` 后不带凭证请求 `/api/history` | 返回 401；带上 `X-API-Token` 后恢复 200 |

---

## 10. 附录

### 10.1 后续版本规划（不在本期验收范围）

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| V2.0 | 名企 / 岗位包级别的行业题库（当前为 9 个行业标签） | 持续扩充 |
| V2.1 | 语音作答与题目朗读 | **Beta 已实现**（讯飞语音听写 + 浏览器 TTS，F12） |
| V2.2 | 面试历史与能力成长曲线 | 历史、详情、导出、删除已实现（Turso，F13）；成长曲线可视化待做 |
| V2.3 | 后台历史分页 / 详情 / 统计图表 | 接口已就绪（F13/F14），Vue 后台已接入分页、详情、统计卡、7 天趋势与行业/阶段筛选；能力成长曲线待做 |
| V2.4 | 多用户账号体系与按用户隔离的数据归属 | 待做（当前为部署级单口令，N9） |

> V1.2 中列为后续的「PDF 报告导出」与「题库扩充至 200 题、按行业定制」两项，
> 已在本版实现（F9 扩充、F10 新增），题库当前 98 题。
> V1.9 曾删除 Vue + FastAPI 并行界面；Beta 因线上部署与交互体验需要又恢复为 Vue 主站，
> 两套界面共用同一套编排器与工具，见 §6.1。

### 10.2 与代码的对应关系

本文档所有验收标准均可在仓库中定位到实现或测试：

| 需求 | 实现位置 | 测试位置 |
| --- | --- | --- |
| F1 | `ui/front.py:render`、`ui/interview.py:setup_form`、`mcp_server/document.py` | `tests/integration/test_app_flow.py`、`tests/unit/test_document.py` |
| F2 | `ui/interview.py:interview_body`、`ui/shell.py:topbar` | 同上 |
| F3 | `ui/report.py:render_report`、`ui/components.py` | 同上 |
| F4 | `agent/agents/resume.py`、`jd.py` | `tests/unit/test_agents.py` |
| F5 | `mcp_server/toolkit.py:match_competencies` | `tests/unit/test_toolkit.py` |
| F6 | `agent/orchestrator.py` | `tests/unit/test_orchestrator.py` |
| F7 | `agent/orchestrator.py:_run_cross_exam` | 同上 |
| F8 | `mcp_server/rubric.py`、`agent/agents/report.py` | `tests/integration/test_golden_interview.py` |
| F9 | `mcp_server/toolkit.py:render_report_md/export_report`、`mcp_server/pdf_report.py`、`ui/report.py:build_export_name` | `tests/unit/test_toolkit.py`、`tests/unit/test_report_export.py` |
| F10 | `mcp_server/question_bank.py`、`agent/orchestrator.py:_bank_hints` | `tests/unit/test_question_bank.py`、`test_orchestrator.py` |
| F11 | `agent/intent.py`、`agent/orchestrator.py:answer`、`ui/interview.py` | `tests/unit/test_intent.py` |
| N1 | `agent/config.py` | `tests/integration/test_app_flow.py` |
| N2 | `agent/tools.py` | `tests/integration/test_mcp_server.py` |
| N3 | `agent/llm.py`、`ui/front.py`、`ui/interview.py` | `tests/unit/test_llm_parse.py`、`tests/integration/test_app_flow.py` |
| N4 | `tests/`（**463 个默认用例 + 11 条 `slow`**）+ `.github/workflows/ci.yml` | 全部测试即本需求的验收；CI 每次 push 自动执行，覆盖率基线 99% |
| N5 | `agent/orchestrator.py`（打分与出题并行、作答期间预取） | `tests/unit/test_prefetch.py`；云端实测见 `docs/stability-check.md` §3 V5 |
| N6 | `mcp_server/sandbox.py` | `tests/unit/test_toolkit.py` |
| N7 | `agent/llm.py`、`agent/prompts/` | `tests/unit/test_llm_parse.py` |
| N8 | `agent/orchestrator.py:retry`、`app.py`、`ui/report.py` | `tests/unit/test_orchestrator.py`、`tests/integration/test_app_flow.py` |
| 界面三视图 | `app.py`、`ui/shell.py`、`ui/theme.py`、`ui/components.py`、`ui/rules.py` | `tests/integration/test_pages.py`、`tests/unit/test_components.py` |
| 只读后台 | `ui/admin.py`、`agent/telemetry.py` | `tests/integration/test_admin_page.py` |
| BUG-01 | `mcp_server/document.py:sanitize_text` | `tests/unit/test_document.py` |
| BUG-06 | `agent/text.py`、`agent/agents/report.py` | `tests/unit/test_text.py` |
| BUG-07 | `agent/text.py:is_duplicate_question`、`agent/orchestrator.py:_ask_next_question`、`agent/prompts/` | `tests/unit/test_text.py`、`test_orchestrator.py` |
| F12 | `agent/asr_xfyun.py`、`agent/voice.py`、`frontend/src/useRecorder.js`、`useSpeech.js` | `tests/unit/test_voice.py`、`tests/integration/test_interview_api.py` |
| F13 | `agent/store.py`、`agent/persistence.py`、`interview_api.py`（`/api/history*`） | `tests/unit/test_store.py`、`tests/integration/test_interview_api.py` |
| F14 | `interview_api.py`（`/api/stats`、`/api/config`、`/api/admin/config`）、`frontend/src/AdminView.vue` | `tests/integration/test_interview_api.py`、`tests/unit/test_store.py` |
| N9 | `interview_api.py:require_api_access`、`agent/config.py:load_access_config` | `tests/integration/test_interview_api.py` |
| N10 | `interview_api.py:enforce_request_size`、`agent/ratelimit.py` | `tests/unit/test_ratelimit.py`、`tests/integration/test_interview_api.py` |
| N11 | `interview_api.py:restore_entry`、`agent/store.py`、`agent/telemetry.py` | `tests/unit/test_store.py`、`tests/integration/test_interview_api.py` |
| Vue 前端 | `frontend/src/App.vue`、`InterviewView.vue`、`AdminView.vue`、`api.js` | `tests/browser/test_smoke.py`（`slow`） |
