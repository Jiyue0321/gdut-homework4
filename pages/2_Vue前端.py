"""在 Streamlit 内嵌 Vue 版界面。

Vue 页面由 FastAPI（`interview_api.py`）提供，Streamlit 本身不执行 FastAPI。
本页只负责「把已经启动的 Vue 地址嵌进来」：

- 本机演示：默认嵌入 <http://127.0.0.1:8000>，先按 README 启动 uvicorn；
- 云端演示：在 Streamlit Secrets 或环境变量里配置 `VUE_APP_URL`，
  指向独立部署的 FastAPI 服务（见 `docs/deploy-vue.md`）。

Streamlit Cloud 只运行 Streamlit 进程，不能直接跑 FastAPI，因此不配置
`VUE_APP_URL` 时本页只能连本机地址；这是架构边界，不是页面 bug。
"""

from __future__ import annotations

import json
import os
from urllib.error import URLError
from urllib.request import urlopen

import streamlit as st

DEFAULT_URL = "http://127.0.0.1:8000"


def _configured_url() -> tuple[str, bool]:
    """优先 Secrets，其次环境变量；都没有时退回本机地址。"""
    try:
        value = st.secrets.get("VUE_APP_URL", "")
    except Exception:
        value = ""
    value = str(value or os.getenv("VUE_APP_URL", "")).strip()
    return (value.rstrip("/") or DEFAULT_URL, bool(value))


def _probe(url: str) -> tuple[bool, str]:
    """从服务端探一下 /api/config，用于区分「没启动」和「跨域被浏览器拦」。"""
    try:
        with urlopen(f"{url}/api/config", timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, ValueError, OSError):
        return False, "无法连接"
    if not payload.get("configured"):
        return True, "已连接，但服务端未配置模型 API Key"
    return True, "已连接"


url, explicit = _configured_url()

st.title("Vue 版 AI 面试")
st.caption("按原型实现的 Vue 3 界面；真正的面试引擎由 FastAPI 提供，Streamlit 只做入口。")

ok, message = _probe(url)

if ok:
    st.success(f"{message}：{url}")
elif explicit:
    st.error(
        f"无法连接 `{url}`。请确认 FastAPI 服务已启动，且该地址对外可访问；"
        "Render 免费实例休眠后首次打开约需 30–60 秒。"
    )
else:
    st.warning(
        "当前使用本机默认地址 `http://127.0.0.1:8000`，但没有检测到 FastAPI。"
        "本机演示请先在项目根目录启动它：\n\n"
        "```powershell\n"
        ".\\\\.venv\\\\Scripts\\\\python.exe -m uvicorn interview_api:app --host 127.0.0.1 --port 8000\n"
        "```\n\n"
        "Streamlit Cloud 上请改用独立部署的地址：在应用 Secrets 中设置 "
        "`VUE_APP_URL = \"https://你的服务地址\"`。没有公网后端时，"
        "可在本机运行 `scripts/serve_public.ps1` 起一个 Cloudflare 临时隧道，"
        "步骤见 `docs/deploy-vue.md` §5。"
    )

with st.expander("为什么不能只部署 Streamlit？", expanded=not ok):
    st.markdown(
        "- Streamlit Cloud 只会执行 `streamlit run app.py`，不会启动 `uvicorn`，"
        "所以 `interview_api.py` 在云端没有进程。\n"
        "- Vue 的 `/api/*` 请求必须打到 FastAPI；把页面嵌进 Streamlit 不会自动带上后端。\n"
        "- 因此正确做法是：**FastAPI + Vue 独立部署一份，Streamlit 通过 iframe 嵌入**。\n"
        "- 两套界面共用同一套 `agent/` 与 `mcp_server/`，数据与评分逻辑完全一致。"
    )

st.iframe(url, height=900)

st.caption(
    "如果上方区域空白：本机请检查 uvicorn 是否在 8000 端口；"
    "云端请检查 `VUE_APP_URL` 与 FastAPI 的健康检查 `/api/config`。"
)
