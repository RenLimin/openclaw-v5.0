# DESIGN — JIRA 内网 Server 版 REST 只读取数能力 v1.0

- 日期：2026-12-10
- 能力 ID：`jira-rest-readonly`
- 组件：`L4-proprietary/components/bangcle-contract`
- 触发：Owner 提供 JIRA 凭证（jira_admin），要求"像 OA/ONES 一样形成独立浏览器自动化取数能力"

## 1. 关键选型：REST API 优先，而非浏览器自动化

Owner 初拟"浏览器自动化，类似 OA/ONES"。经核实后**不采用 Playwright**，改用官方 REST API：

| 维度 | OA / ONES（必须浏览器） | JIRA（应用 API） |
|---|---|---|
| 认证 | SSO + IAM 2FA，直连 token 易过期 | Basic Auth 长期有效 |
| 接口 | GraphQL 动态字段、页面上下文 XHR | 稳定 REST API v2，官方文档化 |
| 分页/批量 | 需模拟滚动/容器视图 | `startAt/maxResults` 原生分页 |
| 可测 | 依赖真实 Chrome/CDP | HTTP 可 mock，进单测 |
| 证书/网络 | — | 内网证书过期 + 本机代理需绕开 |

结论：浏览器自动化在这里是**更脆、更难审计**的方案。REST API 完整达成"独立取数"目标，
浏览器仅保留为"管理员禁用 REST"时的降级路径（本期不实现，YAGNI）。

## 2. 实测环境事实（2026-12-10）

- `https://jira.bangcle.com` 解析 `172.16.3.3:443`（内网，在 NO_PROXY 段）。
- 直连必须绕开本机 `HTTP(S)_PROXY=127.0.0.1:7897`，否则 `Connection refused (61)`。
- 证书过期 → 客户端 `CERT_NONE`（内网受控环境）。
- Basic Auth 有效；`text ~ "赛迪"` total=50（命中上限），印证需多关键词扫描。

## 3. 架构

```
cli/contractctl.py jira-search
  └─ services/jira/client.py::JiraClient      # REST：ping/search/get_issue，只读 GET
        ├─ 凭据：env JIRA_USER/JIRA_TOKEN > ~/.openclaw/data/jira/config.json(600)
        ├─ ProxyHandler({}) 强制直连 + 忽略证书
        └─ fail-closed：401/403 Auth / 不可达 Unavailable / 其它 Error
  └─ services/jira/saidi_search.py            # 17词扫描→去重→summary专项过滤→分组
```

## 4. 安全边界（红线）

- **凭据零入库**：只存仓库外 `~/.openclaw/data/jira/config.json`（chmod 600）或环境变量；
  源码/测试/文档不含密码。`git check-ignore` 确认在仓库外。
- **只读**：客户端仅实现 GET（search/issue/mypermissions），无任何写/评论/改状态方法。
- **fail-closed**：通道异常绝不返回空冒充"无记录"；退出码 3=认证、4=不可达、2=其它。

## 5. 赛迪专项检索口径

- 宽词（威胁感知 3356、测评平台 1105）混入大量他客户项目 → 必须靠 summary 专项强特征
  （赛迪/CSTC/中国软件评测/车联网/智能网联/工业APP/工业微服务/测试床/评测中心）收敛。
- 合同号 `KJ1909*` 在 JIRA 无记录（任务管理不挂合同号），命中 0 是正常业务结果。
- 已核实剔除：「3IN-工业APP安全技术研发与试验验证」甲方=**工业互联网创新中心（上海）**，
  非赛迪/非三课题/非2018测试床，系独立商业采购。
- 车企车联网商业合同（上汽大众/长安/知豆）单列，计入"服务车企"证据，不计课题研发。

## 6. 不做（范围）

- 不做浏览器/Playwright 降级（REST 未被禁用，无需）。
- 不做写操作、不做附件二进制下载（本期未需要；search 已够取证）。
- 不做"按合同号全局搜单据"（JIRA 本就不挂合同号）。
