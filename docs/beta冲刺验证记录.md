# Beta 冲刺验证记录

> 用途：答辩与博客的证据材料。Alpha §12 已明确「只有截图不算验证」，
> 本文件把**命令输出 + 覆盖率 + 界面截图**三者配对记录，缺失项标「待补」。

**最近更新**：2026-12-15

## 1. 自动化测试

```bash
.\.venv\Scripts\python.exe -m pytest \
  --cov=agent --cov=mcp_server --cov=ui --cov=interview_api --cov-report=term-missing
```

| 指标 | Alpha 基线 | Beta 当前 |
| --- | --- | --- |
| 通过用例 | 212 | **463** |
| 跳过（slow） | 1 | 9 |
| 语句覆盖率 | 86% | **99%**（3493 条语句，未覆盖 36 条） |

Beta 新增的测试模块：

| 测试文件 | 覆盖对象 | 关键断言 |
| --- | --- | --- |
| `tests/unit/test_voice.py` | `agent/asr_xfyun.py`、`agent/voice.py` | 签名 URL 稳定、40 ms 分帧、错误码映射、空音频与超长音频拒绝 |
| `tests/unit/test_store.py` | `agent/store.py` | Turso pipeline 请求形状、HTTP/网络错误转 `StoreError`、建表只执行一次、内存存储 upsert 与排序 |
| `tests/unit/test_config.py` | `VoiceConfig` / `StoreConfig` / 访问口令 | 占位符不算已配置、总开关、Turso 缺一不可 |
| `tests/unit/test_ratelimit.py` | `agent/ratelimit.py` | 令牌桶窗口、突发上限、拒绝分支与空闲桶清理 |
| `tests/integration/test_report_page.py` | 复盘页与面试主体渲染 | 缺文字结论时的降级提示、导出失败与未内嵌字体提示、报告阶段不再渲染答题区 |
| `tests/integration/test_interview_api.py` | `/api/asr`、`/api/history*`、`/api/stats`、`/api/config` | 未配置返回 503、非二进制 415、识别失败 422、历史分页/详情/导出/删除、统计降级、导出/删除的存储故障 503、渲染失败 502、会话恢复降级 404、口令与限流 |
| `tests/browser/test_smoke.py` | 真实 Vue 构建 + 本地 uvicorn | 三视图切换、示例填充、6 轮作答、复盘报告、再面一次；历史统计/筛选/分页、存储降级与构建期口令（`slow`，默认跳过） |

> 说明：所有用例通过 `tests/conftest.py` 的自动 fixture 使用 `MemoryStore`，
> **CI 与本地测试都不会连接真实 Turso 或讯飞**。

### 1.1 浏览器冒烟（Playwright）

```bash
cd frontend && npm install && npm run build && cd ..
pip install -r requirements-browser.txt
playwright install chromium
pytest tests/browser -m slow
```

| 检查项 | 结果 |
| --- | --- |
| 三视图切换 | 前台应用 → 后台管理（题库管理可见）→ 交互与规则说明 → 前台应用 |
| 开始面试 | 填入示例简历与 JD 后 `PUT /api/interviews/{id}` 返回 200，题卡渲染 |
| 完整面试 | 连续 6 轮 `POST /answers` 均返回 200，进入复盘报告（加权总分 / 逐题复盘） |
| 再面一次 | `DELETE /api/interviews/{id}` 返回 204，表单清空并回到录入页 |
| 历史统计与筛选 | 统计卡、7 天趋势与行业 × 阶段组合筛选结果正确 |
| 分页回退 | 删除末页唯一记录后自动回到上一页，统计同步刷新 |
| 存储降级与告警 | `storage=none` 隐藏历史面板；写入失败提示不影响面试继续 |
| 构建期口令 | 注入 `VITE_SITE_GATE` 后可直接查看全部历史详情 |
| 文件导入 | TXT/Markdown 导入回填，不支持的扩展名提示且不清空内容 |
| 后台标签与深链 | `?tab=a4` 直达日志；题库筛选/分页/导出；前进后退恢复视图 |

用例用后台线程启动 uvicorn，挂载真实 `frontend/dist`，模型与存储分别替换为
`tests/fakes.FakeLLM` 和 `MemoryStore`；标记 `slow`，默认 CI 不执行。当前共 **10 条**，
`pytest tests/browser -m slow` → **10 passed**。

## 2. 持久化验证（Turso）

| 步骤 | 命令 / 操作 | 结果 |
| --- | --- | --- |
| 连接与建表 | `build_store().history(5)` | 首次调用自动建 `interviews` / `answers` 表，返回 `[]` |
| 写入 | 启动一场面试并作答 | `interviews.answered` 随轮次增加 |
| 读取 | `GET /api/history?limit=5` | 返回最近记录，`updated_at` 倒序 |
| 清理 | 自测脚本删除 `selftest-1` | 历史重新为空 |
| 降级 | 去掉 `TURSO_*` 两个键 | `storage="none"`，面试流程不受影响 |

环境变量（值不入库）：

```dotenv
TURSO_DATABASE_URL=https://mockstar-<org>.turso.io
TURSO_AUTH_TOKEN=<REDACTED:credential>
```

代码用 `POST /v2/pipeline`，只依赖 `requests`；不使用原生 `libsql` 包，
因此能直接跑在 Streamlit Community Cloud。

## 3. 语音验证（讯飞语音听写）

| 步骤 | 命令 / 操作 | 结果 |
| --- | --- | --- |
| 配置检查 | `python scripts/smoke_asr.py` | 打印 `voice_enabled/configured/available`，签名 URL 生成成功 |
| 连通性实测 | 直接调用 `XfyunASR.transcribe(1 秒静音)` | 握手与鉴权通过，返回「没有识别到有效语音」（说明不是 10105 鉴权失败） |
| 真实转写 | `python scripts/smoke_asr.py --file sample.pcm` | 待录制一段 16 kHz PCM 后补 |
| 前端链路 | 点击「语音作答」 | 待截图：识别文本回填到回答框 |
| 朗读 | 点击「朗读题目」 | 待截图：浏览器 TTS 播放（无 TTS 浏览器不显示按钮） |
| 失败态 | 未填凭证访问 `/api/asr` | 返回 503，提示「语音输入未启用」 |

音频规格：16 kHz / 16 bit / 单声道 PCM，40 ms 一帧（1280 字节），最长 60 秒。
浏览器用 `OfflineAudioContext` 重采样，服务端不依赖 ffmpeg。

## 4. 部署验证

| 项目 | 位置 | 检查方式 |
| --- | --- | --- |
| Vue 主站 | Vercel | 打开首页，浏览器 Network 中 `/api/config` 返回 JSON |
| 后端挂载 | Streamlit Cloud | 直接访问 `/~/+/mockstar/api/config` |
| 重写规则 | `frontend/vercel.json` | 前端无 CORS 报错 |
| 冷启动 | Streamlit 免费实例 | 首次请求 30–60 秒，预热后正常 |

详细步骤见 [deploy-vue.md](deploy-vue.md)。

## 5. 截图清单（待补）

按 `docs/测试截图/README.md` 的命名规范存放，Beta 需要新增：

1. `beta-pytest.png`：`pytest` 末行 `463 passed, 11 deselected` 与覆盖率表
2. `beta-store.png`：`/api/history` 返回真实记录的截图
3. `beta-voice-record.png`：录音中按钮显示计时
4. `beta-voice-result.png`：识别文本已回填到回答框
5. `beta-tts.png`：朗读题目按钮处于「停止朗读」状态
