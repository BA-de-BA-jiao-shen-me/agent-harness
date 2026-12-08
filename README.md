# PyHarness

一个面向企业内网落地场景的 **Python AI Agent 运行时与多租户 Hybrid RAG 平台**（Python 3.11 + FastAPI + Vue 3 + PostgreSQL + Redis + Qdrant + Docker）。

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](#快速启动)
[![FastAPI SSE](https://img.shields.io/badge/API-FastAPI%20SSE-009688.svg)](#整体架构)
[![Vue 3 + TS](https://img.shields.io/badge/Web-Vue3%20%2B%20TS-42b883.svg)](#整体架构)
[![Tests](https://img.shields.io/badge/Tests-63%20Passed-brightgreen.svg)](#测试与压测)

---

## 为什么做这个项目？

很多 Agent Demo 停留在“调 API + 循环执行工具”，但真正在企业内网落地时，很快就会碰到**跨租户数据越权、高危操作无人拦截、多工具串行太慢、断线丢状态、缺乏审计与复现手段**等问题。

PyHarness 聚焦“从 Demo 到可控运行时”的工程环节，把鉴权、策略控制、沙箱隔离、流式调度和多租户检索收敛在一套清晰的模块化 Python 代码里，方便本地直接运行、测试和二次开发。

---

## 核心能力

- **运行时与并发调度 (`pyharness/core/`, `runtime/`)**
  - 插件化微内核（`PluginContext`），支持按 `enterprise / standalone / headless` Profile 装配与可逆卸载；
  - 支持主备模型故障熔断路由、上下文隔离的子代理委派（`SubagentManager`）、`Streamable SSE` 增量推流与 `Last-Event-ID` 断线重连；
  - 基于事件溯源的会话分叉（`/fork`）、上下文增量摘要压缩，以及 `asyncio.gather + Semaphore` 异步并发工具调度与异常自修正熔断。
- **权限、策略与隔离沙箱 (`pyharness/security/`, `policies/`, `mcp/`, `sandbox/`)**
  - JWT / Scoped API Key 鉴权与 RBAC、高危工具审批流（含防自审批 SoD 校验）、RPM 限流及部门级用量统计；
  - YAML 声明式动态策略引擎（ACP），支持 `ALLOW / ASK / DENY` 与影子审计模式、防 SQL 注释绕过及落盘前 DLP 脱敏与 Prompt 注入防护；
  - 兼容标准 MCP（`stdio` 子进程与带认证的 Streamable HTTP）及可插拔执行沙箱（SQLite 只读 Authorizer、Docker / gVisor、E2B、受限子进程）。
- **多租户 Hybrid RAG (`pyharness/rag/`)**
  - 保护表格结构的 Parent-Child 层级切片、多轮指代消解与查询拆解；
  - Okapi BM25 + Qdrant 持久化向量库（检索期强制 `tenant_id` ACL 隔离）+ RRF 融合 + Cross-Encoder 精排。
- **持久化、可观测与工作台 (`pyharness/infra/`, `api/`, `web/`)**
  - 支持 PostgreSQL 16（多 Pod 锁）与 SQLite WAL 存储、每会话 SHA-256 防篡改审计链、Redis Pub/Sub 跨实例审批唤醒、OpenTelemetry Trace 与 Prometheus `/metrics`；
  - 内置免 Node.js 可直接打开的本地 Web 工作台，同时提供 Vue 3 + TypeScript 前端与 `docker-compose.yml` 一键编排。

---

## 整体架构

```mermaid
flowchart TD
    UI["Web / Vue 3 工作台 (SSE 流式 / 会话 Fork / 审计验签 / 审批流)"] --> CP["控制面: AuthN/RBAC + 限流配额 + YAML 策略引擎(ACP) + DLP 护栏"]
    CP --> RT["运行时内核: PluginContext + AgentHarnessEngine + 模型路由 + Subagents"]
    RT --> DATA["持久化与可观测: PostgreSQL / SQLite WAL (SHA-256 审计链) + Redis + OTel/Prometheus"]
    RT --> TOOL["工具与执行隔离: SKILL.md 路由 + MCP (stdio/HTTP) + Docker/E2B/子进程沙箱"]
    RT --> RAG["多租户 Hybrid RAG: 父子切片 + BM25 + Qdrant (Tenant ACL) + RRF + 精排"]
```

---

## 项目结构

```text
├── pyharness/          # 核心后端（api / core / runtime / security / rag / mcp / sandbox / infra / ui）
├── policies/           # YAML 声明式安全策略配置
├── skills/             # 按需加载的技能定义（数据分析、知识检索、运维排障）
├── eval/               # 并发工具调度压测与 RAG 检索链路基准脚本
├── tests/              # 单元、集成与安全红队测试套件
├── web/                # Vue 3 + TypeScript 企业工作台前端
└── docker-compose.yml  # API + PostgreSQL + Redis + Qdrant + 沙箱 + Web 一键部署
```

---

## 测试与压测

以下结果均可在本地一键复现：

- **自动化测试 (`pytest -v`)**：**63 passed（0 Warnings）**，覆盖鉴权/RBAC、SoD 防自审批、跨租户隔离、ACP 策略拦截（含 SQL 注释绕过）、DLP 脱敏、限流配额、模型故障转移、SHA-256 审计验签、Session Fork、断线重连、`stdio` MCP 子进程握手及沙箱逃逸防护。
- **并发工具调度与自修正 (`python eval/benchmark_harness.py`)**：

  | 指标 | 实测结果 | 说明 |
  | :--- | :---: | :--- |
  | 串行工具调用 P50 延迟 (`max_parallel_tools=1`) | **201.43 ms** | 3 路 I/O 工具串行执行 |
  | 异步并发调用 P50 延迟 (`max_parallel_tools=4`) | **76.62 ms** | 并发调度，**延迟降低 62.0%** |
  | SQL Self-Correction 自修正 | **2 / 3 恢复** | 不可恢复用例自动熔断并导出 `eval/out/badcases.jsonl` |

- **Hybrid RAG 链路基准 (`python eval/benchmark_rag.py`)**：
  - 离线端到端验证 `dense`、`bm25`、`hybrid`、`hybrid_rerank` 四种检索链路，完整混合精排（`hybrid_rerank`）实测 P50 延迟 **1.12 ms**。

---

## 快速启动

### 方式一：本地 Python 启动（无需 Docker / Node.js）

```bash
git clone https://github.com/BA-de-BA-jiao-shen-me/agent-harness.git
cd agent-harness
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"

# 1. 运行全部 63 项测试与 2 套基准脚本
pytest -v
python eval/benchmark_harness.py
python eval/benchmark_rag.py

# 2. 启动服务并打开本地 Web 工作台（默认免 Key 演示模式，配置 .env 即可接入真实大模型）
python -m pyharness.cli serve --port 8000 --app
# 工作台:   http://127.0.0.1:8000/
# 健康检查: http://127.0.0.1:8000/health
# 接口文档: http://127.0.0.1:8000/docs
# 监控指标: http://127.0.0.1:8000/metrics
```

### 方式二：Docker Compose 全栈部署

```bash
cp .env.example .env
# 生产环境请在 .env 中配置 HARNESS_JWT_SECRET 与 LLM_API_KEY
docker compose up -d --build
# 访问前端工作台: http://localhost:3000
```

---

## 工作台预览

![PyHarness Web 工作台预览](docs/pyharness_themes_showcase.png)
