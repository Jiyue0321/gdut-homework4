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
| Render（推荐） | 需要公网地址 | 免费额度 | 仓库已带 `Dockerfile` 与 `render.yaml`，一键 Blueprint |
| Hugging Face Spaces | 需要公网地址 | 免费 | 选 Docker SDK，端口改成 7860（见 §5） |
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

## 4. Render 部署（公网）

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

## 5. Hugging Face Spaces（备选）

1. 新建 Space，SDK 选 **Docker**；
2. 把本仓库推到 Space 的仓库；
3. Space 默认只暴露 7860 端口，在 Space 的 `README.md` 元数据里加：

   ```yaml
   app_port: 8000
   ```

4. 在 Space 的 Settings → Variables and secrets 里配置 `OPENAI_API_KEY` 等；
5. 得到 `https://<user>-<space>.hf.space`，同样写进 Streamlit 的 `VUE_APP_URL`。

---

## 6. 常见问题

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| Streamlit 里 iframe 空白 | FastAPI 地址不可达 / 实例休眠 | 先直接打开 `VUE_APP_URL`，确认 `/api/config` 有响应 |
| 页面能开但一操作就报错 | 只托管了静态文件，没有 `/api` | 必须部署 `interview_api.py`，不能只放 `dist/` |
| 提示「未配置模型 API Key」 | FastAPI 侧没读到 Key | 在部署平台配置 `OPENAI_API_KEY`，重启服务 |
| 刷新后会话丢失 | 会话只在 Python 进程内（TTL 1 小时） | 预期行为；重启服务或超时后重新开始 |
| 端口不对 / 健康检查失败 | Render 用 8000，HF 默认 7860 | 按 §5 设置 `app_port`，或改启动命令端口 |

---

## 7. 与主站的关系

- 两套界面共用 `agent/` 与 `mcp_server/`，评分与编排逻辑完全一致；
- Streamlit 主站保持为稳定入口，Vue 版是 Beta 主界面候选；
- 改 `agent/` 或 `mcp_server/` 后，两套界面同时生效，无需分别改；
- 只改界面时，Vue 改 `frontend/src/`，Streamlit 改 `app.py` / `ui/` / `pages/`。
