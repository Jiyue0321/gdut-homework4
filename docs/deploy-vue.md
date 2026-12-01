# Vue 版界面部署说明

**一句话**：Streamlit Cloud 只运行 Streamlit，不会启动 FastAPI；Vue 版要单独部署一份
FastAPI 服务，再在 Streamlit 里用 `VUE_APP_URL` 嵌进去。

---

## 1. 为什么 Streamlit 上看不到 Vue

仓库里现在有两套界面，入口不同：

| 界面 | 入口 | 运行方式 | 依赖 |
| --- | --- | --- | --- |
| Streamlit 主站 | `app.py` | `streamlit run app.py` | 无 Node，无 FastAPI |
| Vue 版 | `interview_api.py` | `uvicorn interview_api:app` | 先 `npm run build` 生成 `frontend/dist` |

Streamlit Cloud 部署时只执行 `streamlit run app.py`，同一容器里没有 `uvicorn` 进程，
所以：

- 直接访问 Streamlit 地址只能看到主站与只读后台，**看不到 Vue 页面**；
- Vue 页面即使通过 iframe 嵌进来，它的 `/api/*` 请求也需要一个真实的 FastAPI 地址；
- 把 `frontend/dist` 放进 Streamlit 的静态目录只能显示外壳，**接口仍然 404**。

因此正确做法不是改 Streamlit，而是**把 FastAPI + Vue 独立部署**，再让 Streamlit 指向它。
Streamlit 侧已经提供入口页 `pages/2_Vue前端.py`，配置一个地址即可。

---

## 2. 方案对比

| 方案 | 适用场景 | 成本 | 说明 |
| --- | --- | --- | --- |
| 本机双进程 | 开发、答辩现场 | 零 | `uvicorn` + `streamlit` 各起一个，Streamlit 默认嵌入 `127.0.0.1:8000` |
| Render | 需要公网地址、能绑卡 | 免费额度 | 仓库已带 `Dockerfile` 与 `render.yaml`，一键 Blueprint |
| Hugging Face Spaces（**无卡首选**） | 需要公网地址、不想绑卡 | 免费 | Docker SDK，仓库带模板与推送脚本，见 §5 |
| 只部署 Streamlit | 只用主站 | 零 | Vue 页面不可用，属于预期行为 |

> 不推荐把 Vue 的构建产物提交进仓库来「假装能显示」：没有后端时，开始面试、
> 作答、导出都会失败，演示效果比不显示更差。

---

## 3. 本机演示（最快）

在项目根目录开两个终端。

终端一，启动 FastAPI（会同时提供 Vue 构建产物）：

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m uvicorn interview_api:app --host 127.0.0.1 --port 8000
```

终端二，启动 Streamlit：

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

打开 Streamlit 后，侧边栏进入「Vue前端」。页面默认嵌入 `http://127.0.0.1:8000`，
服务端探活通过会显示「已连接」。也可以直接访问 <http://127.0.0.1:8000>。

---

## 4. Render 部署（公网，可能需要绑卡）

> 如果注册或创建服务时要求绑定信用卡，不必勉强，直接跳到 §5 用 Hugging Face Spaces，
> 功能完全一样且不需要绑卡。

### 4.1 创建服务

1. 打开 <https://dashboard.render.com>，选择 **New → Blueprint**；
2. 连接 GitHub 仓库 `Jiyue0321/gdut-homework4`；
3. Render 会读取仓库根目录的 `render.yaml`，创建一个 Docker Web 服务；
4. 在环境变量里填 `OPENAI_API_KEY`（必填），其余已在 `render.yaml` 里给默认值；
5. 部署完成后得到形如 `https://mockstar-interview.onrender.com` 的地址。

构建过程就是 `Dockerfile` 里的两段：Node 构建 `frontend/dist` → Python 安装依赖 →
`uvicorn` 起在 8000 端口。

### 4.2 验证

| 检查 | 地址 | 期望 |
| --- | --- | --- |
| 健康检查 | `/api/config` | 返回 JSON，`configured: true` |
| 接口文档 | `/docs` | FastAPI Swagger 可打开 |
| Vue 页面 | `/` | 能看到录入页；能开始一场面试 |
| 报告导出 | 完成面试后点导出 | Markdown / PDF 可下载 |

> Render 免费实例空闲后会休眠，首次打开约 30–60 秒；`render.yaml` 的健康检查
> 只用于部署判定，不负责保活。

### 4.3 让 Streamlit 嵌入它

在 Streamlit Cloud 的应用设置里打开 **Secrets**，加入：

```toml
VUE_APP_URL = "https://mockstar-interview.onrender.com"
```

保存后重启应用，侧边栏「Vue前端」会探测该地址并嵌入。
本地调试也可以临时用环境变量：

```powershell
$env:VUE_APP_URL = "https://mockstar-interview.onrender.com"
```

> Secrets 优先于环境变量；地址末尾的 `/` 会自动去掉。
> 不要把 API Key 写进 `VUE_APP_URL` 或前端代码，密钥只放在 FastAPI 侧。

---

## 5. Hugging Face Spaces（不绑卡，推荐）

Hugging Face 注册只需邮箱，免费 CPU 实例不需要信用卡。Space 用 Docker SDK，
直接复用仓库根目录的 `Dockerfile`；`deploy/huggingface/README.md` 已写好
`sdk: docker` 与 `app_port: 8000` 元数据。

### 5.1 创建 Space

1. 注册 / 登录 <https://huggingface.co>；
2. 打开 <https://huggingface.co/new-space>；
3. 填写：
   - **Space name**：例如 `mockstar-interview`；
   - **License**：随便选；
   - **SDK**：**Docker**；
   - **Hardware**：**CPU basic · 2 vCPU · 16 GB · FREE**；
   - **Visibility**：Public（Private 也能用，但嵌入和分享更麻烦）；
4. 点 **Create Space**。

### 5.2 创建访问令牌

打开 <https://huggingface.co/settings/tokens> → **New token** → 权限选 **Write** →
复制 `hf_...` 开头的令牌（只显示一次）。

### 5.3 推送代码

在项目根目录执行（脚本只推送 git 已跟踪的内容，不会带上 `.env`、`.venv`、`node_modules`）：

```powershell
$env:HF_SPACE = "你的用户名/mockstar-interview"
$env:HF_TOKEN = "hf_你的令牌"
.\scripts\deploy_hf.ps1
```

脚本会用当前 `HEAD` 生成一份干净快照，把 `deploy/huggingface/README.md` 复制成
Space 根目录的 `README.md`，然后强制推送到 Space 的 `main` 分支。Space 检测到推送后
自动构建；以后每次部署重复执行即可。

### 5.4 配置密钥

Space 页面 → **Settings → Variables and secrets**：

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Secret | `OPENAI_API_KEY` | 你的模型 Key |
| Variable | `OPENAI_BASE_URL` | `https://api.deepseek.com/v1` |
| Variable | `OPENAI_MODEL` | `deepseek-chat` |
| Variable | `USE_MCP` | `false` |

保存后点 **Restart Space**。HF 的 Secret 会以环境变量形式注入容器，代码不需要改。

### 5.5 验证与嵌入

- Space 页面右上角 **App** 打开的就是 Vue 界面；
- 也可以直接访问 `https://<用户名>-<space名>.hf.space`（具体地址以 Space 页面
  「Embed this Space」给出的为准）；
- 健康检查：`https://<地址>/api/config` 返回 JSON 且 `configured: true`；
- 接口文档：`https://<地址>/docs`；
- 最后把地址写进 Streamlit Secrets：

  ```toml
  VUE_APP_URL = "https://你的用户名-mockstar-interview.hf.space"
  ```

> 免费 Space 空闲一段时间后会休眠，首次访问需要等待启动；答辩前提前打开预热。
> 会话仍只存在 Python 进程内，Space 重启后需要重新开始面试。

---

## 6. 常见问题

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| Streamlit 里 iframe 空白 | FastAPI 地址不可达 / 实例休眠 | 先直接打开 `VUE_APP_URL`，确认 `/api/config` 有响应 |
| 页面能开但一操作就报错 | 只托管了静态文件，没有 `/api` | 必须部署 `interview_api.py`，不能只放 `dist/` |
| 提示「未配置模型 API Key」 | FastAPI 侧没读到 Key | 在部署平台配置 `OPENAI_API_KEY`，重启服务 |
| 刷新后会话丢失 | 会话只在 Python 进程内（TTL 1 小时） | 预期行为；重启服务或超时后重新开始 |
| 端口不对 / 健康检查失败 | 容器端口与平台不一致 | 本项目统一用 8000；HF 由 `deploy/huggingface/README.md` 的 `app_port: 8000` 指定 |
| HF Space 构建失败 | 根目录 README 缺少 `sdk: docker` | 用 `scripts/deploy_hf.ps1` 推送，它会写入正确的 Space README |
| HF 页面能开但没样式 | 前端未构建或被 `.dockerignore` 排除 | 检查 Docker 构建日志里 `vite build` 是否成功 |

---

## 7. 与主站的关系

- 两套界面共用 `agent/` 与 `mcp_server/`，评分与编排逻辑完全一致；
- Streamlit 主站保持为稳定入口，Vue 版是 Beta 主界面候选；
- 改 `agent/` 或 `mcp_server/` 后，两套界面同时生效，无需分别改；
- 只改界面时，Vue 改 `frontend/src/`，Streamlit 改 `app.py` / `ui/` / `pages/`。
