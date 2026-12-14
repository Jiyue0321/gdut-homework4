# Vue 前端 + Streamlit 后端部署说明

> 适用版本：Beta（2026-12）。前端在 Vercel，后端与外部服务由 Streamlit Community Cloud 的
> 同一个 Python 进程提供。

## 1. 结构

```
浏览器
  ├─ Vue 静态站点（Vercel，frontend/）
  │    └─ /api/*  ──重写──▶ https://interview-agent-test.streamlit.app/~/+/mockstar/api/*
  └─ Streamlit 应用（Community Cloud，app.py）
       ├─ /                     三个视图的原生 Streamlit 界面
       └─ /mockstar/api/*       interview_api.create_app() 挂载的 FastAPI
             ├─ 会话状态：进程内缓存，未命中时从持久化状态恢复
             ├─ 历史记录：Turso（外部，HTTPS）
             └─ 语音转写：讯飞语音听写（外部，WSS）
```

- 只有**一个** Python 进程，链路里没有第二个 Web 服务，也没有前端构建产物在服务端运行。
- 两套界面共用 `agent/` 里的编排器、模型客户端与工具，行为一致。

## 2. Vercel 侧

1. 新建项目，Root Directory 选 `frontend`。
2. 构建命令 `npm run build`，输出目录 `dist`（Vite 默认，`frontend/vercel.json` 已内置）。
3. `frontend/vercel.json` 负责把 `/api/:path*` 重写到 Streamlit 的挂载点：

   ```json
   { "rewrites": [
       { "source": "/api/:path*",
         "destination": "https://interview-agent-test.streamlit.app/~/+/mockstar/api/:path*" }
   ] }
   ```

4. 后端换了域名时只改这一处，然后重新部署前端。
5. 前端默认不需要环境变量。后端启用访问口令时，用户可以在页面中手动输入。

> 演示环境仍可选用 `VITE_SITE_GATE` 自动附带口令，更改后需重新构建。
> 它会被写入公开的静态文件，任何访客都能看到。请勿填入私密口令或模型密钥。

冷启动：免费实例闲置会休眠，第一次 `/api/*` 请求可能等待 30–60 秒，页面会一直转圈；
答辩或演示前先打开一次 Streamlit 首页预热。

## 3. Streamlit 侧

1. 应用入口填 `app.py`，Python 版本 3.13。
2. Settings → Secrets 填入模型与可选能力（TOML）：

   ```toml
   OPENAI_API_KEY = "<REDACTED:credential>"
   OPENAI_MODEL = "deepseek-chat"
   USE_MCP = "true"

   # 可选：语音（讯飞语音听写 流式版）
   VOICE_ENABLED = "true"
   XFYUN_APP_ID = "…"
   XFYUN_API_KEY = "…"
   XFYUN_API_SECRET = "…"
   XFYUN_ASR_LANGUAGE = "zh_cn"

   # 可选：持久化（Turso，URL 必须 https:// 前缀）
   TURSO_DATABASE_URL = "https://<db>-<org>.turso.io"
   TURSO_AUTH_TOKEN = "…"

   # 可选：访问口令与限流（不配口令时接口开放，仅适合本地演示）
   API_ACCESS_TOKEN = "…"
   API_RATE_LIMIT_PER_MINUTE = "120"
   API_RATE_LIMIT_BURST = "40"
   ```

   配置 `API_ACCESS_TOKEN` 后，页面首次收到 401 时会显示口令输入框。手动输入的
   口令仅保留在当前页面内存中，刷新后需重新输入。通过口令验证后可管理跨会话的记录。
   未手动验证时，界面仅为本标签页的面试显示详情、导出和删除入口。此限制仅作用于界面。
   后端未启用口令时，接口仍对外开放。共享口令也无法隔离不同用户的数据。

3. **改 Secrets 必须重启应用**才会生效。
4. 未填语音或 Turso 时不会启动失败：`/api/config` 里 `voice.enabled=false`、`storage="none"`，
   前端自动隐藏语音按钮，历史接口返回空列表。

## 4. 验证清单

| 步骤 | 预期 |
| --- | --- |
| `GET /mockstar/api/config` | 返回 JSON，`configured=true`，`storage` 为 `turso` 或 `none` |
| `GET /mockstar/api/history?limit=5` | 已配置 Turso 时返回真实记录；未配置返回空列表 |
| 前端开一场面试并作答 | 逐题记录写入 Turso，历史接口能查到 |
| 点「语音作答」 | 浏览器请求麦克风，识别文本回填到回答框 |
| 点「朗读题目」 | 浏览器 TTS 读题；无 TTS 的浏览器不显示该按钮 |
| `GET /mockstar/api/asr`（GET 方法） | 405，说明路由存在且只接受 POST |
| 浏览器 Network 检查任一 `/api/*` | 启用口令时请求头带 `X-API-Token` 且返回 200 |
| 未带凭证直接请求 `/mockstar/api/history` | 配置口令后返回 401，`WWW-Authenticate: Bearer` |
| 连续快速请求 `/mockstar/api/interviews/...` | 超过配额返回 429，并带 `Retry-After` |
| 发送超过 12 MB 的 JSON | 返回 413，提示缩小简历或 JD |

## 5. 常见问题

- **前端提示「未收到 Python API 响应」**：重写规则没生效，或 Streamlit 仍在冷启动。
- **`/api/asr` 返回 503**：`VOICE_ENABLED=false` 或讯飞凭证缺失（占位符也算缺失）。
- **`/api/asr` 返回 422 且提示鉴权失败**：检查讯飞控制台里该应用是否开通「语音听写（流式版）」。
- **历史为空但 Turso 已配置**：Secrets 改完没重启；或 `TURSO_DATABASE_URL` 还是 `libsql://` 前缀
  （代码会自动换成 `https://`，但推荐直接写 `https://`）。
- **配置和题库同时返回空的 400**：打开 Streamlit 应用检查休眠提示。若已休眠，
  点击唤醒，等面试界面加载完成，再回到前端点击「重新连接」。
- **`/api/history` 返回 401**：刷新页面并输入后端当前使用的访问口令。
- **历史报告无法下载**：报告需要已保存的会话状态。「再面一次」会清理该状态，
  摘要、逐题作答和日志仍会保留。请在结束会话前下载报告。
- **`/api/*` 返回 429**：触发按 IP 的令牌桶限流；等 `Retry-After` 秒再试，
  或调大 `API_RATE_LIMIT_PER_MINUTE` / `API_RATE_LIMIT_BURST`。
- **跨域**：Vercel 的 `/api/*` 走同源重写，不会产生 CORS 问题；不要把前端直接指向后端域名。
