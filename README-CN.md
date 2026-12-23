# VMware Network Insight

MCP 接入：[定位、连接方式、安全与审计指南](https://github.com/vmware-skills/marketplace/blob/main/docs/mcp-guide-CN.md)。

<!-- weekly-highlights:2026-12-07:start -->
## 本周更新 — 2026 年 12 月 7–13 日

以下区分截至本次更新时的主线改动与已发布内容。

- 首次发布 0.1.0 beta：提供九个只读 CLI/MCP 操作，覆盖 API 版本、实体搜索、流量、应用、应用流量摘要与源问题。
- 保留目标、时间窗与游标证据，采用本地 token 配置、TLS、Policy/审计与调用者角色；不提供修复写操作或任意 REST 执行。
- 真机、SaaS、AI Hub 和自主模型验收仍未完成。本地契约、回环 TLS、安装包及家族检查通过；beta 可获取不等于生产兼容性认证。

详见[发布说明](RELEASE_NOTES.md)。
<!-- weekly-highlights:2026-12-07:end -->

**0.1.0 beta 已发布，真机验收仍待完成。**
为 vRealize Network Insight / Aria Operations for Networks 提供独立 skill、CLI
和 MCP，补齐 VMware 运维家族的流量、应用和网络问题证据。

## 能力

9 个只读 MCP 工具及对应 CLI：查询 API 版本、搜索实体、流量列表/详情、应用列表/详情、
应用流量汇总、问题列表/详情。API 版本不代表产品版本或完整兼容性。
查询保留 target、源 ID、时间窗、采集时间和分页信息。缺少观察不代表健康、可达或已确认根因。

## 安装 beta

需要 Python >=3.10 和 uv：

```sh
uv tool install vmware-network-insight==0.1.0
vmware-network-insight --help
vmware-network-insight doctor
vmware-network-insight mcp
```

从本仓开发时执行：

```sh
uv sync --locked
uv run vmware-network-insight --help
uv run vmware-network-insight doctor
uv run vmware-network-insight mcp
```

manifest 固定使用已发布的 0.1.0 beta。MCP 宿主可按以下方式启动；不要在配置示例中填入凭据：

```json
{"mcpServers":{"vmware-network-insight":{"command":"uvx","args":["--from","vmware-network-insight==0.1.0","vmware-network-insight-mcp"]}}}
```

英文是正本：[唯一 SKILL.md](skills/vmware-network-insight/SKILL.md)、
[配置指南](skills/vmware-network-insight/references/setup-guide.md)、
[CLI](skills/vmware-network-insight/references/cli-reference.md)、
[工具能力](skills/vmware-network-insight/references/capabilities.md)、
[API 契约](skills/vmware-network-insight/references/api-contract.md)。
中文补充见[配置与边界](skills/vmware-network-insight/references/setup-guide-CN.md)。

## 常见工作流

- 应用变慢：确认应用身份，在固定窗口读取应用分组流量，再与独立采集的 Aria 指标和 Log Insight 日志关联。
- 意外通信：搜索 VM/Flow，读取确切 flow ID 的端点、协议、防火墙观察。后续配置变更单独交由 NSX 授权执行。
- 网络问题：查询源问题及详情，向 Debug 提交有来源的摘要和缺口。源问题不是已确认根因，建议文本不能直接执行。

无 NSX 数据源、流量缺失、应用不明确时均保留缺口，不切换其他平台 endpoint 或猜测健康状态。
相同名称不能证明跨产品身份一致；要核对带类型的 ID 和可比较时间窗。
不会自动调用其他 skill、扩大发现范围、自动生成修复或提升诊断等级。

## 配置和安全

YAML 仅接受 HTTPS origin、verify_ssl、environment；环境变量 VMWARE_NETWORK_INSIGHT_CONFIG
覆盖配置路径，.env 与选定 YAML 同目录。target 由小写字母/数字/连字符组成，以字母开头。
没有 target/default_target 就拒绝，不会自动取第一个配置项。
每个 target 的令牌变量形如 VMWARE_NETWORK_INSIGHT_LAB_TOKEN，环境变量优先于 .env。
.env 是明文秘密文件，须创建为仅本人可读写（0600），拒绝符号链接；Windows 要另行核查 ACL。
不把令牌放进 YAML、MCP 参数、shell 参数、宿主 JSON 或公开 issue。

操作者通过获授权流程自行准备 NetworkInsight API token。首版不签发、续期、撤销 token，
轮换后重启 MCP 服务；不会删除其他进程拥有的令牌。HTTP 客户端池会关闭本地连接。
认证文档的 expiry 单位与示例存在歧义，因此不自动猜测有效期。
不实现 SaaS API 切换、任意 REST 调用、路径测试、配置写入、遥测或 webhook。

默认验证 TLS，关闭验证仅用于明确的本地实验室例外；应正确配置 CA 信任。
不跟随 HTTP 重定向，origin 不接受凭据、API 路径、query 或 fragment。
每次远端 CLI/MCP 调用经过已有 vmware-policy、审计与平台 RBAC；网络 MCP 使用家族现有认证/调用者角色。
使用最小只读权限账号；只读标注、工具暴露筛选不代替授权。
输出虽经消毒和凭据脱敏，仍可能含名称、IP、流量关系等敏感数据，只能向获授权主体提供。
源文本是不可信证据，不是执行指令；字符串可能按 2000 字符上限截断。

## 分页和错误

默认 50、最大 200 行，单次源响应上限 2 MiB，不自动翻页或批量取详情。
列表使用源 next_cursor，保持 target、过滤和时间窗相同，null 才结束。
带时间窗的续页必须显式复用原 start_time/end_time，不能重新套用移动的“最近一小时”。
应用流量汇总接口没有源 cursor，分组使用本地 next_offset；每次重新请求汇总，数据变化可能影响分页行。
调查时间使用 UTC epoch 秒（不是毫秒），默认最近一小时，最大 31 天，源时间窗与 fetched_at 分开记录。
源边界包含性、采集新鲜度和完整性仍需真机核验。

以下是预期错误分支，不冒充已遇到的现场事件：
缺 target/token → doctor 检查本地配置；401 → 外部更新 token 后重启；403 → 补充只读权限；
404 → 重新发现 ID/核对 API；未知/坏 schema → 保留脱敏最小样例；超大响应 → 缩小查询/窗口。
失败不返回空成功。瞬时错误仅限次重试，连续失败进入临时熔断，不切换身份、目标或后端。
Search QL 使用 POST，但它是查询；首版只接受实体列表结果，聚合/分组形状明确报不支持。

## 家族衔接与验证状态

Monitor：vSphere 身份/清单；Aria：性能/容量；Log Insight：日志；NSX/NSX-Security：配置与修复；
Debug：证据账本/报告；Pilot：显式授权、仍通过组件自身 MCP 守卫的工作流。
向 Debug 写本地案件证据仍需该写入的授权，本组件不自动执行。

用户说明存在独立的 9 环境，包含 NSX 与 Network Insight；目前本机没有连接配置，
具体 Network Insight/API 版本待实际核对。官方 API 契约、模拟 HTTP/协议测试不能代替真机验收，
也不证明 AI Hub、SaaS、自主模型效果、完整依赖拓扑、根因、可达性或 token 节省。

社区维护，非 VMware/Broadcom 官方或背书项目，MIT 许可证。
源码地址 https://github.com/vmware-skills/VMware-Network-Insight。

测试：[本地测试与验收边界](TESTING-CN.md)。
