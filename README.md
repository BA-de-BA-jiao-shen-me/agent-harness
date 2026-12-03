# PyHarness — Enterprise DSH-Grade Agent Harness Runtime & Hybrid RAG Platform

> 深度对标 **DeepSeek Harness (DSH) + Agentic Control Plane (ACP) + Enterprise AI Hub** 架构标准，从零自研的企业内网可推行级 **AI Agent Harness 平台**（Python 3.11 + FastAPI + Vue 3 + PostgreSQL + Redis + Qdrant + Docker），专注用确定性系统工程驾驭大模型的不确定性。

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](#quick-start)
[![FastAPI SSE](https://img.shields.io/badge/API-FastAPI%20Streamable%20SSE-009688.svg)](#architecture)
[![Vue 3 + TS](https://img.shields.io/badge/Web-Zero--Node%20UI%20%2B%20Vue3%20TS-42b883.svg)](#architecture)
[![Tests](https://img.shields.io/badge/Tests-63%20Passed%20(0%20Warnings)-brightgreen.svg)](#verified-benchmarks)

<p align="center">
  <img src="docs/pyharness_themes_showcase.png" alt="PyHarness 企业级双工作台 5 套 StyleKit 皮肤 × 浅深色双模实拍效果图" width="100%" />
</p>

> **100% 本机真实运行 2× 高清实拍（零外部 CDN · 免 Node.js / 免 Docker）**：内置 **5 套高定离线皮肤**（黑曜瓷白磨砂 / 多巴胺磨砂 / 中国水墨 / 暖纸杂志 / 极客驾驶舱）× **浅色 / 深色 / 跟随系统零闪烁切换**、悬浮玻璃浮岛工作台、呼吸态 AI 光球、非对称 Bento 欢迎页与 FinOps 管理总览，以及全局 `⌘K / Ctrl+K` 命令面板。本地执行 `python -m pyharness.cli serve --port 8000 --app` 即可一键打开独立桌面应用窗口（支持 `?theme=light&style=dopamine` / `?theme=light&style=ink` 等 URL 参数瞬时直达）。

---

## Why PyHarness?

市面上大量 Agent Demo 停留在“调 API + 循环执行”，在企业多部门规模化上线时会迅速暴露 **越权跨租户泄露、自提自批高危操作、死循环打爆预算、无策略拦截删库、断线丢失轨迹** 等致命痛点。PyHarness 将全套 L4 企业级运行时治理收敛在清晰透明的零黑盒模块化架构中：

* **Enterprise Security Control Plane (`pyharness/security/`, `policies/`)**：标准 HS256 JWT / Scoped API Key / 可信网关透传三模鉴权（`AuthManager`）+ `ContextVar` 全链路主体传播、**四眼原则（SoD）防自审批与审批人身份强绑定**、声明式 YAML **动态策略引擎 ACP**（支持 `DENY` / `ASK` / `ALLOW` 与影子 `AUDIT` 灰度模式、防 SQL 注释绕过）、**DLP 脱敏 + 间接 Prompt 注入隔离护栏**（落盘前脱敏保护审计日志），以及 **滑动窗口 RPM 限流 + 部门级 FinOps Token/USD 配额账本**（`/api/v1/admin/usage`）。
* **Cordis-Inspired Plugin Kernel, Subagents & Multi-Model Router (`pyharness/core/`, `runtime/`)**：基于 `PluginContext`（`provide` / `effect` LIFO 可逆卸载 / `enterprise` & `standalone` & `headless` Profiles）的可组合插件微内核；支持主备故障转移熔断与 `reasoning`/`fast` 分层路由的 **`ModelRouterLLMClient`**；具备上下文硬隔离、策略/护栏全继承与防递归防提权的 **`SubagentManager` (`ctx.subagents`)**；`stream=True` 真增量 SSE 推流与防劈裂上下文增量摘要压缩。
* **Tamper-Evident Multi-Pod Event Journal & Observability (`pyharness/runtime/journal_store.py`, `infra/`)**：支持 **PostgreSQL 16 多 Pod 事务建议锁 + SQLite WAL 异步写盘** 的存储 Seam、每会话 **SHA-256 防篡改审计哈希链（`/audit/verify`）**、基于事件溯源的 **Session Branching / Forking（`/fork`）**、Redis Pub/Sub 跨实例审批唤醒与 **`Last-Event-ID` 断线重连（`/stream`）**，以及原生 **OpenTelemetry GenAI Trace + Prometheus `/metrics`**。
* **Standard MCP (`stdio` + OAuth/Bearer HTTP) & Pluggable Safe Sandboxes (`pyharness/mcp/`, `sandbox/`, `skills/`)**：按轮次瞬态注入的 `SKILL.md` 动态路由 + `allowed_tools` 双层强管控；支持内存、**受控净空环境变量 `StdioMCPTransport` 子进程**与带 OAuth/Bearer 透传 + `Mcp-Session-Id` 的 Streamable HTTP MCP 桥；SQLite 内核 `set_authorizer` 只读沙箱（含外部只读仓库适配器 Seam）与 **`DockerSandboxProvider`（`--network=none` / gVisor `runsc`）/ `E2BSandboxProvider`（Firecracker MicroVM）/ 加固独立子进程** 三态可插拔 Python 沙箱。
* **Multi-Tenant Enterprise Hybrid RAG (`pyharness/rag/`)**：表格完整保护的 **Parent-Child 层级切片**、Query 多轮指代消解与多跳拆解、中英文 Okapi BM25 + **Qdrant 持久化向量库（UUIDv5 幂等更新、重启自动恢复、Agent 对话期强制 `tenant_id` ACL 隔离）** + RRF 融合 + Cross-Encoder 精排。
* **Full-Stack Enterprise Workbench & Eval Flywheel (`pyharness/api/`, `web/`, `eval/`)**：Vue 3 企业工作台（JWT/API-Key 鉴权栏、`Fork` 分叉、`断线重连`、`SHA-256 审计验签`、策略告警与子代理委派卡片、主管跨用户 SoD 审批收件箱）、6 服务安全加固 `docker-compose.yml` 一键部署及自动化评测套件。

---

## Architecture

```mermaid
flowchart TD
    WEB["Vue 3 企业工作台 (JWT/API-Key / Fork 分叉 / 断线重连 / 审计验签 / 主管审批收件箱)"] -->|"Streamable SSE & Control API"| CP["控制面: AuthN/RBAC + FinOps Quota (429) + ACP 动态策略引擎 + DLP/防注入护栏"]
    CP --> CTX["Cordis 风格 PluginContext 微内核 (Profiles / 可逆 effect)"]
    CTX --> RT["AgentHarnessEngine (真流式 SSE + Multi-Model Failover Router + ctx.subagents 子代理)"]
    RT --> DATA["分布式持久化与可观测: PostgreSQL/WAL (SHA-256 审计链 & Session Fork) + Redis Pub/Sub + OTel/Prometheus"]
    RT --> TOOL["隔离执行与生态: SKILL.md 瞬态路由 + MCP (Stdio/OAuth HTTP) + SQL Authorizer + Docker/E2B/子进程沙箱 Seam"]
    RT --> RAG["Multi-Tenant Hybrid RAG: 表格保护父子切片 + BM25 + Qdrant (强制租户 ACL) + RRF + 精排"]
```

---

## Verified Benchmarks（本机实测输出）

所有测试与压测均可在仓库内通过 CI 或本地一键复现：

* **全量单元、集成与企业红队测试 (`pytest -v`)**：**37 passed in 2.52s（0 Warnings）**
  * 覆盖 JWT/API-Key 鉴权与 `401`/`403`、四眼审批防自批防伪造、跨租户 Session 与对话期 RAG ACL 隔离、ACP 策略引擎硬阻断（含 SQL 注释绕过防御）与影子审计、DLP 落盘前脱敏与 Prompt 注入围栏、RPM `429` 限流与部门 FinOps 报表、Cordis 插件可逆卸载、主备模型熔断降级、`ctx.subagents` 策略继承与递归守卫、SHA-256 防篡改验签与 Session Fork、`Last-Event-ID` 断线重连、真实 `StdioMCPTransport` 子进程握手、Docker/E2B/子进程防 RCE 逃逸与 Qdrant 幂等重启恢复。
* **Agent Harness 并发工具调度与自修正实测 (`python eval/benchmark_harness.py`)**：
  | 指标 | 实测结果 | 说明 |
  | :--- | :---: | :--- |
  | 串行工具调用 P50 延迟 (`max_parallel_tools=1`) | **200.90 ms** | 3 路 60ms I/O 工具串行执行 |
  | 异步并发调用 P50 延迟 (`max_parallel_tools=4`) | **76.83 ms** | **`asyncio.gather + Semaphore`，延迟降低 61.8%** |
  | SQL Self-Correction 异常自修复验证 | **2 / 3 恢复** | 1 条不可恢复轨迹自动触发熔断并导出至 `eval/out/badcases.jsonl` |
* **Hybrid RAG 离线基准 (`python eval/benchmark_rag.py`)**：
  * 含 14 个相近工业设备型号/电压等级难负例切片，11 条多领域测试查询下 `hybrid_rerank` 实现 **100.0% Top-1/Top-3 Recall、MRR@3 = 1.0000、P50 = 1.08 ms**。

---

## Quick Start

### 方式一：本地 Python 一键启动（默认 `dev_anonymous` 零配置体验全套功能）

```bash
git clone <your-repo-url>
cd agent-harness
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"

# 1. 运行全部 53 项自动化测试与 2 套压测基准
pytest -v
python eval/benchmark_rag.py
python eval/benchmark_harness.py

# 2. 免 Node.js / 免 Docker 一键以独立桌面应用窗口启动企业双工作台（默认免 Key 演示模式；配置 .env 即切真实大模型）
python -m pyharness.cli serve --port 8000 --app
# 双工作台首页:     http://127.0.0.1:8000/
# 健康与插件状态:   http://127.0.0.1:8000/health
# Prometheus 指标:  http://127.0.0.1:8000/metrics
# Swagger 文档:     http://127.0.0.1:8000/docs
```

### 方式二：Docker Compose 企业级生产一键部署（API + PostgreSQL 16 + Redis + Qdrant + Docker Sandbox Proxy + Vue 3 Web）

```bash
cp .env.example .env
# 生产环境请在 .env 中配置强随机 HARNESS_JWT_SECRET 与 LLM_API_KEY
docker compose up -d --build
# 浏览器打开企业流式工作台: http://localhost:3000
```
