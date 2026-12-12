# DESIGN · 经营驾驶舱即 BDMS 首页（v1.0）

- 日期：2026-12-09
- 提出：Rex（owner）
- 状态：待审核（未审核不建设）
- 关联：DESIGN-DASHBOARD-COCKPIT-v1.0.md、OPERATIONS-DASHBOARD-COCKPIT-v1.0.md

## 1. 目标

- BDMS 根路径 `/` 打开即为**经营驾驶舱**，而不是旧的「首页概览」导航页。
- 驾驶舱不再是脱离系统的独立全屏页，而是**BDMS 系统的有机首页**：统一侧栏导航、统一顶栏、统一主题机制，视觉与其他页面同属一个设计体系。
- 旧首页概览（服务状态 / 功能导航 / 账期）不删除，平移到 `/overview`。
- 旧地址 `/cockpit/` 保持可访问，向后兼容（书签、既有测试）。

## 2. 现状

| 路径 | 内容 | 布局 |
|---|---|---|
| `/` | 首页概览（功能导航瓦片 + 服务状态 + 动态账期） | web-common 标准布局（侧栏 236 + topbar 56） |
| `/cockpit/`、`/cockpit` | 经营驾驶舱（5 卡指标 / 九级分布 / 15 项 KPI / 风险清单 / 重点客户 / K15 维护） | **独立深色全屏 HTML**，无侧栏，header 自带「← 返回交付管理系统」 |
| `/dashboard` | 交付统计看板 | web-common 标准布局 |

侧栏「统计看板」组现有两个入口：统计看板 `/dashboard`、经营驾驶舱 `/cockpit/`。

实现要点：
- `/cockpit/` 由 `bdms/modules/cockpit/web/app.py` 的 `create_app()` 提供，`page.html` 以纯文本 `read_text()` 直接返回（**不走 Jinja**）。
- 主应用 `bdms/web/main.py` 用 `include_router` 并入其全部路由（单端口 8000）。
- 服务由 launchd `com.bdms.server` 托管（uvicorn 127.0.0.1:8000），改代码后须 `launchctl kickstart -k` 重启。

## 3. 路由与信息架构

| 路径 | 改造后 |
|---|---|
| `/` | **经营驾驶舱（系统首页）**，web-common 标准布局内嵌驾驶舱，`active_page=home` |
| `/overview` | 旧「首页概览」内容平移（功能导航 + 系统状态 + 动态账期） |
| `/cockpit/`、`/cockpit` | 保留：渲染独立全屏版驾驶舱（standalone，向后兼容），返回链接仍指向 `/` |
| 其余页面 | 不变 |

侧栏调整：

- 「概览」组：
  - `home` 🛰️ **经营驾驶舱** → `/`（原 🏠 首页概览替换）
  - `overview` 🏠 系统概览 → `/overview`（新增）
- 「统计看板」组：移除「经营驾驶舱」条目（已升级为首页，避免重复入口），仅保留 `dashboard` 统计看板。
- 其余分组不动。

## 4. 视觉设计（重点）

### 4.1 设计原则

驾驶舱是「数据作战室」，不是普通表单页。融合不是把深色面板简单塞进浅色壳子，而是：

1. **统一框架**：侧栏 / topbar / 主题按钮 / 折叠手柄 / 字号体系全部复用 web-common，不再有自己的 header 和返回链接。
2. **保留作战室质感**：驾驶舱内容区恒为深色（行业内数据大屏/监控台惯例），与浅色系管理页形成「舞台焦点」对比；进入系统第一眼看到的是经营态势，不是功能目录。
3. **token 收敛**：驾驶舱现有私有颜色（`--bg/--card/--line/--txt...`）改为 scoped 变量，集中定义在一个 `[data-cockpit]` 块，圆角/间距向系统 token（`--r-md=10px`、`--s-*`）看齐，消除「两套设计语言」。

### 4.2 布局

- `/` 页 `extends base.html`：
  - topbar 标题「经营驾驶舱」，右侧操作区放：截止账期标签（原 header 的 cutoff）、`单页总览 · 点击行穿透` 小标签；主题切换按钮保持系统原样。
  - `<main class="main" data-cockpit>` 内为驾驶舱面板流：内容区高度 `calc(100vh - 56px)`，内部纵向滚动，保持现有**手风琴 + 右侧 420px 穿透抽屉**的单页交互不变。
  - main padding 收紧（12px 16px，驾驶舱信息密度高于普通页）。
- standalone `/cockpit/` 维持现有全屏深色 header 版本（片段共用，见 4.4）。

### 4.3 配色（scoped，恒深色作战室）

```
[data-cockpit]{
  --ck-bg:#0f1420; --ck-card:#1a2233; --ck-card-2:#161d2e;
  --ck-line:#2a3550; --ck-txt:#e6ecf7; --ck-mut:#8a97b3;
  --ck-accent:#4c8dff; --ck-ok:#2fbf71; --ck-warn:#e6a23c;
  --ck-bad:#ef5b5b; --ck-na:#5b6783;
}
```

- 驾驶舱内所有面板/表格/卡片/表单引用 `--ck-*`，无论系统浅色还是深色主题，驾驶舱**恒深色**；系统深色主题下侧栏/顶栏自然趋近驾驶舱色，整体更沉浸。
- 状态色（达标/接近/未达/风险高中低）保持现有语义不变。
- 风险行淡红底、重点客户 ⭐、KPI code 字体等细节保留。

### 4.4 模板复用（避免两份代码）

- 抽出驾驶舱主体片段 `modules/cockpit/web/_cockpit_body.html`：六个面板 + 抽屉 + 全部 JS（不含 `<html>/<head>/<body>` 外壳、不含 standalone header）。
- `modules/cockpit/web/page.html` 改为 Jinja 模板：完整 HTML 外壳（深色背景 + header + 返回链接）+ `{% include "_cockpit_body.html" %}`；`app.py` 由「read_text 直返」改为 `Jinja2Templates` 渲染。
- 主应用新增 `web/templates/cockpit.html`：`extends base.html`，topbar 区由布局提供，content 内 `{% include %}` 同一主体片段（片段内 JS 使用绝对路径 `/cockpit/api/*`，两个宿主下均成立）。
- 片段 JS 里原引用 standalone header 的逻辑（cutoff 节点）在两个宿主都存在，不破坏。

### 4.5 验收（视觉/交互）

- `/` 打开：左侧栏在、🛰️ 经营驾驶舱高亮；右侧为深色驾驶舱，5 张总览卡渲染真实数据。
- 侧栏折叠 236↔68、主题切换、移动端菜单在 `/` 均正常。
- 九级表 9 行、KPI 表 15 行、风险行 ≥2；行点击右侧抽屉穿透；风险三动作、重点客户切换、K15 维护在 `/` 下完整可用。
- `/` 无水平溢出、console/pageerror=0、`/cockpit/api/*` 无 4xx/5xx。
- 浅色主题下：白侧栏 + 深色驾驶舱舞台，无刺眼撞色（卡片圆角/描边/间距统一）；深色主题下整体趋近统一深色。
- `/overview` 保留旧首页全部信息（导航瓦片 + 服务状态 + 动态账期文案）。
- `/cockpit/` standalone 版渲染与改造前一致。

## 5. 测试改动

- `tests/e2e_ui_regression.py`
  - PAGES：`("/","首页概览")` → `("/overview","首页概览")`，并新增 `("/","经营驾驶舱")`。
  - TestHome 的动态账期/服务状态用例改打 `/overview`；新增 `/` 驾驶舱渲染断言（侧栏 active、总览卡、无溢出）。
- `tests/e2e_all_pages.py`：第一轮「首页」检查改 `/overview`；第二轮路径清单 `/` 保留（驾驶舱）并加 `/overview`。
- `tests/cockpit/test_web_http.py`：`/cockpit/` 返回 200 且含「交付经营驾驶舱」断言不变（standalone 保留）；新增对主应用 `/` 的覆盖（如该套件已引主应用则同处追加）。
- `tests/cockpit/test_web_visual.py`：standalone `/cockpit/` 用例不变；新增 `/` 嵌入版截图回归（侧栏+驾驶舱同框）。

## 6. 实施步骤

1. 抽 `_cockpit_body.html`；`page.html` 转 Jinja 外壳；`app.py` 改 Jinja2Templates。
2. `templates/cockpit.html` + scoped 深色 CSS；`main.py`：`/` 渲染驾驶舱、新增 `/overview`、更新 sidebar_items。
3. 更新 4 个测试文件；隔离临时 index 提交（不碰并行会话在途暂存）。
4. `launchctl kickstart -k gui/$(id -u)/com.bdms.server` 重启；curl + 真实浏览器验证；截图留档。

## 7. 风险与对策

- **并行在途工作**：cockpit app.py/page.html/queries.py 当前有未提交改动（工作区为新版、index 为旧版，今日 13:1x 修改）。实施时仅在**工作区新版**上增量修改，绝不 reset/checkout/动 index；提交用隔离临时 index。
- **恒深色 vs 跟随主题**：见待拍板 ①。
- 独立子应用无 web-common 静态资源 → 嵌入版只存在于主应用模板，standalone 不 extends base.html，资源不缺失。

## 8. 待 Rex 拍板

1. **驾驶舱配色**：A=恒深色作战室（推荐，数据台惯例、视觉焦点强）；B=跟随系统浅/深主题做两套配色（工作量+1 套浅色驾驶舱）。
2. **旧 `/cockpit/` 地址**：保留 standalone 全屏版（推荐）；还是 302 跳到 `/`（少维护一份外壳）。
3. **旧首页入口**：放「概览」组第二行「系统概览」（推荐）；或收进「系统」组。
