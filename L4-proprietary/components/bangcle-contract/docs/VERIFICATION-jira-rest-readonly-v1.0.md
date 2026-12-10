# VERIFICATION — JIRA REST 只读取数能力 v1.0

- 日期：2026-12-10
- 能力 ID：`jira-rest-readonly`
- 配套：`DESIGN-jira-rest-readonly-v1.0.md`

## 1. 单元测试（离线 mock，9 passed）

`tests/unit/test_jira_client.py`：

```
9 passed in ~1.7s
```

覆盖：
- 凭据缺失败-closed（抛 JiraError）、env 优先、config 坏 JSON 报错；
- search 自动分页（2 页 total=3 拼齐）；
- HTTP 401 → JiraAuthError；URLError → JiraUnavailable；
- 专项过滤保留强特征、剔除"某银行威胁感知"宽词噪声；
- 分组：API验证 / 3IN上海剔除 / 车企商业 / 赛迪测试床；_slim 字段裁剪。

## 2. 真实链路实测（2026-12-10，只读）

| 用例 | 命令 | 结果 |
|---|---|---|
| 连通+认证 | `jira-search --ping` | ✅ JIRA 会话有效 |
| 原生 JQL | `--jql 'key = CCR-7429'` | total=1，命中"车联网专项-移动威胁感知-验证API接口有效性" |
| 赛迪扫描 | `--saidi --json-out ...` | 17词并集 **7168** → summary 过滤 **75** |

`--saidi` 分组（与人工脚本结果一致）：

```
车联网专项平台_API验证    6
赛迪与测试床_直属        47
待核采购_非赛迪_3IN上海   13   # 已核实甲方=工业互联网创新中心上海，剔除
车企商业车联网合同        8
其他专项相关             1
```

## 3. fail-closed 实测

- 错误凭据 `JIRA_USER=bad JIRA_TOKEN=bad --ping` → `❌ 认证失败 HTTP 401`，**退出码 3**。
- 空环境变量回落仓库外 config（优先级 env > file，符合设计）。
- 缺配置文件且无 env：单测验证抛 JiraError（不静默用空凭据）。

## 4. 安全核验

- 凭据文件 `~/.openclaw/data/jira/config.json` 权限 `-rw-------`（600），目录 700。
- `git check-ignore` = outside-repo，凭据不在版本库。
- 源码/单测/文档全文无明文密码（grep 自查）。
- 客户端仅 GET，无写方法。

## 5. 局限

- 仅 REST 路径；若将来管理员禁用 Basic Auth/REST，需另建浏览器降级（本期不做）。
- 内网证书校验关闭（受控内网，已在 DESIGN §2 记录）。
- 合同号在 JIRA 无记录，非缺陷。
