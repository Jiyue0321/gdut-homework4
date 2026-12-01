"""设计令牌与全局样式：把 `prototype/index.html` 的视觉搬进 Streamlit。

这是全项目**唯一**注入 CSS 的地方。所有规则只依赖 Streamlit 的稳定钩子：

- `st.container(key="card_xxx")` 会在 DOM 上留下 `st-key-card_xxx` 类；
- 按钮用 `kind` / `data-testid="stBaseButton-*"`；
- 其余用 `data-testid="st*"`。

升级 Streamlit 后先跑 `tests/integration/test_theme.py`，再手工走查一遍：
样式失效只会「变回默认外观」，不影响功能。
"""

from __future__ import annotations

import streamlit as st

# 与原型 prototype/index.html 同一套色板
BLUE = "#2E5EAA"
BLUE_DARK = "#22467F"
BLUE_LIGHT = "#E8EEF7"
INK = "#1F2937"
MUTED = "#5A6472"
LINE = "#D5DDE8"
GREEN = "#2B7A5C"
GREEN_LIGHT = "#EAF5EF"
RED = "#9B3B37"
RED_LIGHT = "#FDEDEC"
AMBER_LIGHT = "#FFF4E5"
SURFACE = "#FFFFFF"
BACKGROUND = "#F5F7FA"
SHADOW = "0 6px 20px rgb(31 59 110 / 10%)"


CSS = f"""
<style>
:root {{
  --ms-blue: {BLUE};
  --ms-blue-dark: {BLUE_DARK};
  --ms-blue-light: {BLUE_LIGHT};
  --ms-ink: {INK};
  --ms-muted: {MUTED};
  --ms-line: {LINE};
  --ms-green: {GREEN};
  --ms-green-light: {GREEN_LIGHT};
  --ms-red: {RED};
  --ms-red-light: {RED_LIGHT};
  --ms-amber-light: {AMBER_LIGHT};
  --ms-surface: {SURFACE};
  --ms-background: {BACKGROUND};
  --ms-shadow: {SHADOW};
}}

/* ---------------------------------------------------------------- 页面骨架 */
header[data-testid="stHeader"],
[data-testid="stDecoration"],
[data-testid="stToolbar"],
#MainMenu, footer {{ display: none !important; }}

.stApp {{ background: var(--ms-background); }}
.block-container {{
  max-width: 1180px;
  padding-top: 1.1rem;
  padding-bottom: 2.4rem;
}}
[data-testid="stVerticalBlock"] {{ gap: 0.85rem; }}
[data-testid="stHorizontalBlock"] {{ gap: 1rem; }}

/* ---------------------------------------------------------------- 顶栏 */
div[class*="st-key-topbar"] {{
  background: linear-gradient(100deg, #22467F, #2E5EAA 55%, #4A7BC8);
  border-radius: 12px;
  padding: 12px 24px;
  margin-bottom: 20px;
  box-shadow: 0 2px 10px rgb(0 0 0 / 15%);
}}
div[class*="st-key-topbar"] > [data-testid="stVerticalBlock"] {{ gap: 0; }}
div[class*="st-key-topbar"] > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"] {{
  gap: 24px;
  align-items: center;
}}

/* 品牌：白底方块 + 主副标题 */
/* Streamlit 的 markdown 容器带 margin-bottom:-16px，会把两行品牌块撑到框外，
   导致 align-items:center 按单行高度居中；顶栏内清零即可 */
div[class*="st-key-topbar"] [data-testid="stMarkdownContainer"] {{ margin-bottom: 0 !important; }}
.ms-brand {{ display: flex; align-items: center; gap: 10px; color: #fff; }}
.ms-brand .mark {{
  display: grid; place-items: center; flex: 0 0 32px;
  width: 32px; height: 32px; border-radius: 9px;
  background: #fff; color: var(--ms-blue);
  font-size: 15px; font-weight: 800; line-height: 1;
}}
.ms-brand .t {{ display: block; font-size: 18px; font-weight: 700; letter-spacing: .5px; line-height: 1.35; }}
.ms-brand .s {{
  display: block; font-size: 11px; font-weight: 400;
  color: #fff; opacity: .85; letter-spacing: 1px; line-height: 1.3;
}}

/* 导航行：靠右、按内容宽度排列 */
div[class*="st-key-topnav"] > [data-testid="stVerticalBlock"] {{ gap: 0; }}
div[class*="st-key-topnav"] [data-testid="stHorizontalBlock"] {{
  justify-content: flex-end;
  gap: 6px;
  align-items: center;
}}
div[class*="st-key-topnav"] [data-testid="stColumn"] {{
  flex: 0 0 auto;
  width: auto;
  min-width: 0;
}}
div[class*="st-key-topnav"] [data-testid="stPageLink"] {{ margin: 0; }}
div[class*="st-key-topnav"] [data-testid="stPageLink"] a {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 8px 18px;
  border: 1px solid rgb(255 255 255 / 45%);
  border-radius: 8px;
  background: rgb(255 255 255 / 10%);
  color: #fff !important;
  text-decoration: none;
  white-space: nowrap;
  transition: background .2s, border-color .2s;
}}
div[class*="st-key-topnav"] [data-testid="stPageLink"] a p {{
  color: inherit !important;
  font-size: 14px;
  font-weight: 600;
  letter-spacing: .3px;
  margin: 0;
}}
div[class*="st-key-topnav"] [data-testid="stPageLink"] a:hover {{
  background: rgb(255 255 255 / 22%);
  border-color: #fff;
}}
div[class*="st-key-navlink_current"] a {{
  background: #fff !important;
  border-color: #fff !important;
}}
div[class*="st-key-navlink_current"] a p {{
  color: var(--ms-blue-dark) !important;
  font-weight: 700 !important;
}}

/* ---------------------------------------------------------------- 标题 */
.ms-h1 {{ margin: 4px 0 2px; color: var(--ms-blue-dark); font-size: 22px; font-weight: 700; }}
/* 页面里唯一用到 st.subheader 的是复盘报告标题，对齐 ms-h1 的字号与颜色 */
[data-testid="stHeading"] h3,
[data-testid="stMain"] h3 {{
  color: var(--ms-blue-dark) !important;
  font-size: 22px !important;
  font-weight: 700 !important;
  margin: 4px 0 6px !important;
}}
.ms-sub {{ margin: 0; color: var(--ms-muted); font-size: 13px; }}
.ms-h2 {{
  margin: 0 0 12px; padding-left: 10px;
  border-left: 4px solid var(--ms-blue);
  color: var(--ms-blue-dark); font-size: 16px; font-weight: 700;
}}
.ms-section {{
  margin: 18px 0 8px; padding-left: 10px;
  border-left: 4px solid var(--ms-blue);
  color: var(--ms-blue-dark); font-size: 15px; font-weight: 700;
}}

/* ---------------------------------------------------------------- 卡片 */
div[class*="st-key-card_"] {{
  background: var(--ms-surface);
  border: 1px solid var(--ms-line);
  border-radius: 14px;
  padding: 18px 20px 16px;
  margin-bottom: 16px;
  box-shadow: var(--ms-shadow);
}}
div[class*="st-key-card_"] [data-testid="stVerticalBlock"] {{ gap: 0.55rem; }}
div[class*="st-key-flat_"] {{
  background: var(--ms-surface);
  border: 1px solid var(--ms-line);
  border-radius: 12px;
  padding: 14px 16px;
}}

/* ---------------------------------------------------------------- 按钮 */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {{
  border-radius: 9px;
  border: 1px solid var(--ms-line);
  background: var(--ms-surface);
  color: var(--ms-blue-dark);
  font-weight: 600;
  min-height: 38px;
  box-shadow: none;
}}
.stButton > button:hover {{ border-color: #c7d6ec; background: #f4f8fe; color: var(--ms-blue-dark); }}
/* 主按钮：普通按钮是 kind=primary，表单里的提交按钮是 kind=primaryFormSubmit */
button[kind="primary"],
button[data-testid="stBaseButton-primary"],
button[kind="primaryFormSubmit"],
button[data-testid="stBaseButton-primaryFormSubmit"] {{
  background: var(--ms-blue) !important;
  border-color: var(--ms-blue) !important;
  color: #fff !important;
}}
button[kind="primary"]:hover,
button[data-testid="stBaseButton-primary"]:hover,
button[kind="primaryFormSubmit"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
  background: var(--ms-blue-dark) !important;
  border-color: var(--ms-blue-dark) !important;
  color: #fff !important;
}}
.stButton > button:disabled, .stDownloadButton > button:disabled {{
  opacity: .55; background: var(--ms-surface); color: var(--ms-muted);
}}
/* 表单默认带边框，原型里没有，这里抹平 */
[data-testid="stForm"] {{
  border: 0;
  padding: 0;
  background: transparent;
}}

/* ---------------------------------------------------------------- 表单控件 */
/* Streamlit 1.66 把边框画在外层容器上且宽度为 0，所以要命中 RootElement */
[data-testid="stTextInputRootElement"],
[data-testid="stTextAreaRootElement"],
[data-testid="stNumberInputContainer"],
[data-testid="stSelectbox"] > div > div {{
  border: 1px solid var(--ms-line) !important;
  border-radius: 9px !important;
  background: #FBFCFE !important;
  transition: border-color .15s, box-shadow .15s;
}}
[data-testid="stTextInputRootElement"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within,
[data-testid="stSelectbox"] > div > div:focus-within {{
  border-color: var(--ms-blue) !important;
  box-shadow: 0 0 0 3px rgb(46 94 170 / 18%) !important;
}}
[data-testid="stTextArea"] textarea,
[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input {{
  border-radius: 9px !important;
  border: 0 !important;
  background: transparent !important;
  color: var(--ms-ink) !important;
  font-size: 14px;
}}
[data-testid="stWidgetLabel"] p {{
  color: var(--ms-blue-dark) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
}}
[data-testid="stFileUploaderDropzone"] {{
  border: 1px dashed #C7D6EC !important;
  border-radius: 10px !important;
  background: #FBFCFE !important;
  padding: 10px 12px;
}}
[data-testid="stFileUploaderDropzone"] button {{
  border-radius: 8px; border-color: var(--ms-line); color: var(--ms-blue-dark);
}}
[data-testid="stFileUploaderDropzoneInstructions"] {{
  color: var(--ms-muted) !important;
  font-size: 12px !important;
}}

/* ---------------------------------------------------------------- 折叠 / 表格 / 代码 */
[data-testid="stExpander"] details {{
  border: 1px solid var(--ms-line);
  border-radius: 9px;
  background: #FBFCFE;
}}
[data-testid="stExpander"] summary {{
  color: var(--ms-blue-dark);
  font-size: 13px;
  font-weight: 600;
}}
.ms-table-wrap {{ max-width: 100%; overflow-x: auto; border-radius: 10px; }}
.ms-table {{ width: 100%; border-collapse: collapse; font-size: 13px; background: #fff; }}
.ms-table th {{
  background: var(--ms-blue-light); color: var(--ms-blue-dark);
  text-align: left; padding: 9px 10px; border: 1px solid #CBD9EE;
  font-size: 12px; white-space: nowrap;
}}
.ms-table td {{ padding: 8px 10px; border: 1px solid #E7EDF5; vertical-align: top; }}
.ms-table th:first-child,
.ms-table td:first-child {{ white-space: nowrap; }}
.ms-table tbody tr:nth-child(even) {{ background: #FAFCFF; }}
.ms-table tbody tr:last-child td {{ border-bottom: 1px solid #E7EDF5; }}

.ms-log {{
  font-family: Consolas, "Courier New", monospace; font-size: 12px;
  background: #0F2038; color: #B9D4F5; border-radius: 10px;
  padding: 14px 16px; line-height: 1.9; overflow-x: auto; white-space: pre-wrap;
}}
.ms-log .t {{ color: #7FB3F0; }}
.ms-log .ok {{ color: #7BD3A6; }}
.ms-log .wn {{ color: #F2C879; }}
.ms-log .er {{ color: #F08B87; }}

/* ---------------------------------------------------------------- 统计卡 */
.ms-grid4 {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }}
.ms-grid2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
.ms-stat {{
  background: #fff; border: 1px solid var(--ms-line); border-radius: 12px;
  padding: 16px; text-align: center; box-shadow: 0 6px 20px rgb(31 59 110 / 8%);
}}
.ms-stat .v {{ font-size: 26px; font-weight: 800; color: var(--ms-blue); line-height: 1.2; }}
.ms-stat .v.sm {{ font-size: 19px; }}
.ms-stat .v.green {{ color: var(--ms-green); }}
.ms-stat .k {{ font-size: 12px; color: var(--ms-muted); margin-top: 4px; }}
.ms-stat .d {{ font-size: 11px; color: var(--ms-green); margin-top: 4px; }}
.ms-stat .d.warn {{ color: #96641A; }}

/* ---------------------------------------------------------------- 指标卡 */
[data-testid="stMetric"] {{
  background: #fff;
  border: 1px solid var(--ms-line);
  border-radius: 12px;
  padding: 14px 16px;
  box-shadow: 0 6px 20px rgb(31 59 110 / 8%);
}}
[data-testid="stMetricLabel"] p,
[data-testid="stMetricLabel"] {{
  color: var(--ms-muted) !important;
  font-size: 12px !important;
  font-weight: 600 !important;
}}
[data-testid="stMetricValue"] {{
  color: var(--ms-blue) !important;
  font-size: 26px !important;
  font-weight: 800 !important;
  line-height: 1.3 !important;
}}

/* ---------------------------------------------------------------- 步骤条 / 进度条 */
.ms-steps {{
  display: flex; gap: 8px; margin: 0 0 18px; padding: 10px;
  border: 1px solid var(--ms-line); border-radius: 12px; background: #fff;
  list-style: none;
}}
.ms-steps li {{
  flex: 1; display: flex; align-items: center; justify-content: center; gap: 7px;
  padding: 9px 4px; border-radius: 9px; color: var(--ms-muted);
  font-size: 13px; font-weight: 600; text-align: center;
}}
.ms-steps li .n {{
  display: inline-grid; place-items: center; flex: 0 0 22px; height: 22px;
  border-radius: 50%; background: var(--ms-blue-light); color: var(--ms-blue);
  font-size: 12px;
}}
.ms-steps li.active {{ background: var(--ms-blue); color: #fff; }}
.ms-steps li.active .n {{ background: #fff; }}
.ms-steps li.done {{ background: var(--ms-green-light); color: var(--ms-green); }}
.ms-steps li.done .n {{ background: #fff; color: var(--ms-green); }}

.ms-progress {{
  height: 9px; margin: 8px 0 4px; border-radius: 20px;
  overflow: hidden; background: var(--ms-blue-light);
}}
.ms-progress span {{
  display: block; height: 100%; border-radius: 20px;
  background: linear-gradient(90deg, #2E5EAA, #5B8EDB);
}}

/* ---------------------------------------------------------------- 题卡 / 轮次 */
.ms-qcard {{
  margin-bottom: 8px;
  padding: 16px 18px; border: 1px solid #CBD9EE; border-radius: 12px;
  background: linear-gradient(135deg, #F4F8FE, #fff);
}}
.ms-question {{ margin: 8px 0 6px; font-size: 17px; font-weight: 700; color: var(--ms-ink); }}
.ms-turn {{
  margin-top: 10px; padding: 12px 14px;
  border: 1px solid var(--ms-line); border-radius: 10px; background: #fff;
}}
.ms-turn .ms-row {{ display: flex; align-items: center; gap: 10px; }}
.ms-turn .ms-spacer {{ flex: 1; }}
.ms-turn p {{ margin: 8px 0 0; color: var(--ms-ink); }}
.ms-turn .ms-answer {{ color: var(--ms-muted); font-size: 13px; }}

/* ---------------------------------------------------------------- 徽标 / 提示 */
.ms-pill {{
  display: inline-block; padding: 2px 10px; border-radius: 20px;
  margin-right: 4px; font-size: 11px; font-weight: 700; white-space: nowrap;
}}
.ms-pill.hr {{ background: #E8F0FF; color: var(--ms-blue); }}
.ms-pill.tech {{ background: var(--ms-green-light); color: var(--ms-green); }}
.ms-pill.pressure {{ background: var(--ms-red-light); color: var(--ms-red); }}
.ms-pill.warn {{ background: var(--ms-amber-light); color: #865813; }}
.ms-pill.ok {{ background: var(--ms-green-light); color: var(--ms-green); }}
.ms-pill.gray {{ background: #EEF1F5; color: var(--ms-muted); }}

.ms-alert {{
  margin: 10px 0 0; padding: 10px 14px;
  border-left: 4px solid #D9534F; border-radius: 8px;
  background: var(--ms-red-light); color: var(--ms-red); font-size: 13px;
}}
.ms-note {{
  margin: 10px 0; padding: 10px 14px;
  background: var(--ms-green-light); border-left: 4px solid #3B8C6E;
  border-radius: 8px; color: #2B6B53; font-size: 12.5px;
}}
.ms-banner {{
  margin: 12px 0 16px; padding: 10px 16px;
  background: linear-gradient(90deg, #FFF9EC, #FFFDF7);
  border: 1px solid #F0D9A6; border-left: 4px solid #D9A441;
  border-radius: 10px; color: #7A5514; font-size: 13px;
}}
.ms-hint {{ color: var(--ms-muted); font-size: 12px; }}
.ms-green {{ color: var(--ms-green); }}
.ms-muted {{ color: var(--ms-muted); }}
.ms-error {{ color: var(--ms-red); }}
.ms-flow {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 0; padding: 0; list-style: none; }}
.ms-flow .node {{
  padding: 12px 8px; border: 1px solid #C7D6EC; border-radius: 10px;
  background: var(--ms-blue-light); color: var(--ms-blue-dark);
  font-weight: 600; text-align: center; font-size: 13px;
}}
.ms-flow small {{ display: block; margin-top: 2px; font-weight: 400; color: var(--ms-muted); font-size: 11px; }}

/* ---------------------------------------------------------------- 后台顶部标签 */
div[class*="st-key-admin_tabs"] {{ margin-bottom: 6px; }}
div[class*="st-key-admin_tabs"] [data-testid="stHorizontalBlock"] {{ gap: 8px; }}
div[class*="st-key-admin_tabs"] button {{
  border-radius: 9px; border: 1px solid var(--ms-line);
  background: #fff; color: var(--ms-blue-dark); font-weight: 600;
}}
div[class*="st-key-admin_tabs"] button[kind="primary"],
div[class*="st-key-admin_tabs"] button[data-testid="stBaseButton-primary"] {{
  background: var(--ms-blue); border-color: var(--ms-blue); color: #fff;
}}

/* ---------------------------------------------------------------- 页脚 */
.ms-foot {{
  margin-top: 26px; padding-top: 16px;
  border-top: 1px solid var(--ms-line);
  color: var(--ms-muted); font-size: 12px; text-align: center;
}}

/* ---------------------------------------------------------------- 窄屏 */
@media (max-width: 900px) {{
  .ms-grid4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  div[class*="st-key-topbar"] > [data-testid="stVerticalBlock"] > [data-testid="stHorizontalBlock"] {{
    flex-wrap: wrap;
    gap: 12px;
  }}
  div[class*="st-key-topnav"] [data-testid="stHorizontalBlock"] {{
    justify-content: flex-start;
    flex-wrap: wrap;
  }}
}}
@media (max-width: 640px) {{
  .block-container {{ padding-left: .8rem; padding-right: .8rem; }}
  .ms-grid4, .ms-grid2, .ms-flow {{ grid-template-columns: minmax(0, 1fr); }}
  .ms-steps li {{ flex-direction: column; gap: 3px; font-size: 11px; }}
}}
</style>
"""


def inject() -> None:
    """注入全局样式；每个页面入口调用一次即可（重复调用无害）。"""
    st.markdown(CSS, unsafe_allow_html=True)
