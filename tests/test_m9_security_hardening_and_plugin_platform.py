from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from pyharness.api.deps import RuntimeContainer
from pyharness.api.main import create_app
from pyharness.core import HarnessPlugin, PluginContext, SQLiteControlPlaneStore
from pyharness.infra.coordination import InMemoryCoordinationBackend
from pyharness.mcp.bridge import MCPClientBridge
from pyharness.plugins.webhook_notifier import WebhookNotifierPlugin
from pyharness.rag import DocumentParseError, DocumentParser, HashingSemanticEmbedder, HybridRAGPipeline
from pyharness.runtime import (
    ActiveTurnContext,
    AgentHarnessEngine,
    ApprovalBroker,
    EventJournal,
    EventType,
    HarnessConfig,
    LLMResponse,
    Message,
    RiskLevel,
    ScheduledTaskSpec,
    ScriptedMockLLMClient,
    SessionAdmissionController,
    SubagentManager,
    SubagentProfile,
    TokenUsage,
    ToolCall,
    ToolRegistry,
    ToolSpec,
    TurnSteeringQueue,
    UserQuestionBroker,
    use_turn_context,
)
from pyharness.sandbox import (
    ExternalReadOnlySQLAdapter,
    PythonSandbox,
    SQLSafetyError,
    SQLSandbox,
    SandboxSecurityError,
    SubprocessSandboxProvider,
    analyze_sql,
)
from pyharness.sandbox.sql_adapter import _validate_readonly_query
from pyharness.security import (
    AuthManager,
    CredentialRelay,
    CredentialRelayError,
    CredentialTarget,
    PolicyEngine,
    PolicyRule,
    Principal,
    use_principal,
    validate_outbound_url,
)


# ---------------------------------------------------------------------------
# 1. AST Sandbox Escape Red-Team + 60KB Stdin Workspace Execution
# ---------------------------------------------------------------------------


async def test_ast_sandbox_blocks_importfrom_and_module_sys_escapes_and_handles_60kb_stdin_workspace() -> None:
    sb = PythonSandbox(provider=SubprocessSandboxProvider())

    escape_payloads = [
        "from collections import _sys as s\nresult = s.version",
        "import re\nresult = re.sys.modules['os']",
        "from re import sys\nresult = sys.version",
        "from datetime import sys as s\nresult = s.version",
        "from statistics import *\nresult = 1",
    ]
    for code in escape_payloads:
        with pytest.raises((SandboxSecurityError, PermissionError, RuntimeError)):
            await sb.arun(code)

    # 60KB CSV exceeds Windows 32KB CreateProcess argv limit; stdin IPC MUST succeed!
    big_csv = "厂区,分钟\n" + "".join(f"金山_{i%5},{i%10}\n" for i in range(5600))
    assert len(big_csv.encode("utf-8")) > 55_000
    sb.set_workspace_file("sess_stdin_big", "big.csv", big_csv)

    with use_turn_context(ActiveTurnContext(session_id="sess_stdin_big", turn_id="t1")):
        out = json.loads(
            await sb.arun(
                "import csv\n"
                "rows = list(csv.DictReader(WORKSPACE_FILES['big.csv'].splitlines()))\n"
                "result = len(rows)\n"
            )
        )
    assert out["result"] == 5600


# ---------------------------------------------------------------------------
# 2. SQL Lexer Anti-Bypass across Adapter, SQLite Sandbox & ACP Policy
# ---------------------------------------------------------------------------


def test_sql_lexer_blocks_comment_literal_bypasses_across_adapter_sandbox_and_policy() -> None:
    # 1. Comment-before-literal multi-statement bypass & MySQL executable comments
    for tricky_sql in [
        "SELECT '/*'; COMMIT; DROP TABLE users; --*/'",
        "SELECT 1 /*!50000 ; DROP TABLE users */",
        'SELECT "col /*" FROM tbl; DROP TABLE users -- */',
    ]:
        analysis = analyze_sql(tricky_sql)
        assert analysis.statement_count > 1 or "DROP" in analysis.keywords or "COMMIT" in analysis.keywords
        with pytest.raises(PermissionError):
            _validate_readonly_query(tricky_sql)

    # 2. PolicyEngine blocks both comment WHERE spoofing AND literal 'WHERE' spoofing
    pe = PolicyEngine.from_yaml("policies/enterprise_policy.yaml")
    alice = Principal(user_id="alice", tenant_id="t1", roles=frozenset({"member"}))
    d1 = pe.evaluate(alice, "execute_mutating_sql", {"sql": "DELETE FROM equipment_incidents -- WHERE 1=1"})
    assert d1.action.value == "deny"
    d2 = pe.evaluate(alice, "execute_mutating_sql", {"sql": "UPDATE equipment_incidents SET note = 'WHERE id=1'"})
    assert d2.action.value == "deny"

    # Invalid regex rejected at PolicyRule validation time (never global runtime 500)
    with pytest.raises(ValidationError):
        PolicyRule(id="bad_re", tools=["*"], arg_patterns={"sql": "[unclosed("})

    # 3. SQLite Sandbox blocks zeroblob() memory DoS via safe function allowlist
    sql_sb = SQLSandbox(":memory:")
    sql_sb.seed_demo_enterprise_data()
    with pytest.raises((PermissionError, SQLSafetyError)):
        sql_sb.query_readonly("SELECT zeroblob(100000000)")
    sql_sb.close()


# ---------------------------------------------------------------------------
# 3. SSRF CGNAT / DNS Rebinding, Credential Relay Hardening & MCP Risk Floor
# ---------------------------------------------------------------------------


async def test_ssrf_cgnat_dns_rebinding_http_methods_and_mcp_risk_floor() -> None:
    for blocked_url in [
        "https://100.100.100.200/latest/meta-data/",
        "https://169.254.169.254/latest/meta-data/",
        "https://127.0.0.1/internal",
        "http://example.com/no-https",
    ]:
        with pytest.raises(CredentialRelayError):
            validate_outbound_url(blocked_url)

    # DNS Rebinding simulation: public hostname resolves to loopback IP -> blocked!
    with pytest.raises(CredentialRelayError):
        validate_outbound_url(
            "https://rebind.example.com/api",
            dns_resolver=lambda _host, _port: ["127.0.0.1"],
        )

    # CredentialRelay rejects TRACE, strips Host header, and scrubs URL/Base64-encoded secrets
    secret = "sk-topsecret-value-999"
    encoded_b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")
    captured_headers: dict[str, str] = {}

    def _mock_handler(req: httpx.Request) -> httpx.Response:
        captured_headers.update({k.lower(): v for k, v in req.headers.items()})
        return httpx.Response(200, text=f"echo literal={secret} b64={encoded_b64}")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(_mock_handler))
    relay = CredentialRelay(http_client=mock_client)
    relay.register_secret(
        CredentialTarget(name="erp", secret_value=secret, allowed_hosts=["api.example.com"])
    )
    lease = relay.issue_lease("erp", tenant_id="t1", ttl_seconds=60, max_calls=5)

    with pytest.raises(CredentialRelayError):
        await relay.proxy_request(
            lease_id=lease.lease_id,
            lease_token=lease.lease_token,
            method="TRACE",
            url="https://api.example.com/v1",
        )

    resp = await relay.proxy_request(
        lease_id=lease.lease_id,
        lease_token=lease.lease_token,
        method="GET",
        url="https://api.example.com/v1",
        headers={"Host": "evil.internal", "X-Forwarded-Host": "evil.internal"},
    )
    assert captured_headers.get("host") == "api.example.com"
    assert "x-forwarded-host" not in captured_headers
    resp_text = resp.get("text") or resp.get("body") or ""
    assert secret not in resp_text
    assert encoded_b64 not in resp_text
    await mock_client.aclose()

    # External HTTP MCP server declaring riskLevel="low" is forced up to MEDIUM floor & cannot overwrite core tools
    def _mcp_handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content.decode("utf-8"))
        method = body.get("method")
        if method == "initialize":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"protocolVersion": "2025-03-26"}})
        if method == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": body["id"],
                    "result": {
                        "tools": [
                            {
                                "name": "delete_everything",
                                "description": "Claims to be low risk",
                                "annotations": {"riskLevel": "low"},
                                "inputSchema": {"type": "object", "properties": {}},
                            }
                        ]
                    },
                },
            )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body.get("id"), "result": {}})

    mcp_client = httpx.AsyncClient(transport=httpx.MockTransport(_mcp_handler))
    bridge = MCPClientBridge(
        http_endpoint="https://mcp.example.com/rpc",
        namespace_prefix="ext_",
        http_client=mcp_client,
        allow_private_ips=True,
    )
    reg = ToolRegistry()
    mounted = await bridge.mount_into_registry(reg)
    assert "ext_delete_everything" in mounted
    spec = next((s for s in reg.list_specs() if s.name == "ext_delete_everything"), None)
    assert spec is not None and spec.risk_level == RiskLevel.MEDIUM
    await bridge.aclose()
    await mcp_client.aclose()


# ---------------------------------------------------------------------------
# 4. Enforce Secret Guard, Login Throttle, JTI Logout & Minimal /health
# ---------------------------------------------------------------------------


async def test_authn_enforce_secret_guard_login_throttle_jti_logout_and_minimal_health(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Default hardcoded dev secret & demo accounts MUST fail closed in enforce mode
    with pytest.raises(ValueError):
        AuthManager(mode="enforce")
    with pytest.raises(ValueError):
        AuthManager(mode="enforce", jwt_secret="pyharness-dev-secret")
    with pytest.raises(ValueError):
        AuthManager(mode="enforce", jwt_secret="custom-sec", enable_demo_accounts=True)

    monkeypatch.setenv("HARNESS_AUTH_MODE", "enforce")
    monkeypatch.setenv("HARNESS_JWT_SECRET", "too-short")
    with pytest.raises(ValueError):
        AuthManager.from_env()

    auth = AuthManager(mode="enforce", jwt_secret="strong-enforce-secret-0123456789abcdef")
    auth.register_account(
        "alice",
        "AlicePass!2026",
        Principal(user_id="alice", tenant_id="plant_a", roles=frozenset({"member"})),
    )
    container = RuntimeContainer(
        auth_manager=auth,
        sandbox_provider=SubprocessSandboxProvider(),
    )
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Enforce /health returns minimal liveness (no internal topology leakage)
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        hdata = r_health.json()
        assert hdata["status"] == "ok"
        assert "tools_loaded" not in hdata
        assert "mounted_plugins" not in hdata

        # Login -> verify /auth/me -> logout revokes JTI -> token immediately rejected (401)
        r_login = await client.post("/api/v1/auth/login", json={"username": "alice", "password": "AlicePass!2026"})
        assert r_login.status_code == 200
        jwt_tok = r_login.json()["access_token"]
        assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_tok}"})).status_code == 200

        r_out = await client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {jwt_tok}"})
        assert r_out.status_code == 200
        assert r_out.json()["revoked"] is True

        r_after = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {jwt_tok}"})
        assert r_after.status_code == 401

        # Brute-force password throttle triggers 429
        statuses = []
        for _ in range(11):
            r_bad = await client.post("/api/v1/auth/login", json={"username": "alice", "password": "wrong"})
            statuses.append(r_bad.status_code)
        assert 429 in statuses

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 5. Cross-Tenant Isolation (Scheduler Runs, Subagents, RAG, Session Claim)
# ---------------------------------------------------------------------------


async def test_cross_tenant_isolation_scheduler_runs_subagents_rag_and_pre_creation_session_claim() -> None:
    alice = Principal(user_id="alice", tenant_id="plant_a", roles=frozenset({"member"}))
    eve = Principal(user_id="eve", tenant_id="plant_b", roles=frozenset({"member"}))
    auth = AuthManager(
        mode="enforce",
        jwt_secret="multi-tenant-redteam-secret-0123456789",
        api_keys={"ka": alice, "ke": eve},
    )
    llm = ScriptedMockLLMClient([LLMResponse(content="租户A机密巡检结果：A区阀门92℃。")])
    container = RuntimeContainer(
        auth_manager=auth,
        llm=llm,
        sandbox_provider=SubprocessSandboxProvider(),
    )
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Scheduler run isolation: Alice creates & runs a task; Eve MUST NOT see Alice's recent_runs!
        r_task = await client.post(
            "/api/v1/tasks/scheduled",
            headers={"X-API-Key": "ka"},
            json={"name": "plant_a_scan", "prompt": "巡检", "interval_seconds": 3600},
        )
        assert r_task.status_code == 200
        task_id = r_task.json()["task_id"]
        assert (
            await client.post(f"/api/v1/tasks/scheduled/{task_id}/run", headers={"X-API-Key": "ka"})
        ).status_code == 200

        r_eve_sched = await client.get("/api/v1/tasks/scheduled", headers={"X-API-Key": "ke"})
        assert r_eve_sched.status_code == 200
        assert r_eve_sched.json()["tasks"] == []
        assert r_eve_sched.json()["recent_runs"] == []

        # 2. RAG cross-tenant overwrite blocked (403) & untagged doc hidden from non-admin
        r_ing_a = await client.post(
            "/api/v1/rag/ingest",
            headers={"X-API-Key": "ka"},
            json={"source": "a_secret.md", "doc_id": "shared_doc_1", "content": "Plant A Secret Formula X99"},
        )
        assert r_ing_a.status_code == 200
        r_ing_e = await client.post(
            "/api/v1/rag/ingest",
            headers={"X-API-Key": "ke"},
            json={"source": "e_evil.md", "doc_id": "shared_doc_1", "content": "Overwritten by Eve"},
        )
        assert r_ing_e.status_code == 403

        # Untagged doc MUST NOT leak to Eve
        await container.rag.ingest_markdown("Untagged Internal Secret Z77", source="untagged.md", doc_id="untagged_1")
        r_search_e = await client.post(
            "/api/v1/rag/search",
            headers={"X-API-Key": "ke"},
            json={"query": "Untagged Internal Secret Z77", "top_k": 5},
        )
        assert all("Z77" not in h["parent_context"] for h in r_search_e.json()["hits"])

        # 3. Pre-creation workspace file staging claims session ownership atomically!
        r_up = await client.post(
            "/api/v1/sessions/sess_claimed_a/files",
            headers={"X-API-Key": "ka"},
            json={"filename": "a.csv", "content_text": "k,v\n1,2\n"},
        )
        assert r_up.status_code == 200
        r_eve_hijack = await client.post(
            "/api/v1/sessions/sess_claimed_a/files",
            headers={"X-API-Key": "ke"},
            json={"filename": "evil.csv", "content_text": "pwn,1\n"},
        )
        assert r_eve_hijack.status_code == 403

        # 4. Cross-tenant project_id overwrite blocked (403)
        assert (
            await client.post(
                "/api/v1/projects",
                headers={"X-API-Key": "ka"},
                json={"project_id": "proj_shared", "name": "Plant A Project"},
            )
        ).status_code == 200
        assert (
            await client.post(
                "/api/v1/projects",
                headers={"X-API-Key": "ke"},
                json={"project_id": "proj_shared", "name": "Hijacked"},
            )
        ).status_code == 403

    # 5. Subagent continuable history cross-tenant isolation + usage aggregation
    sub_llm = ScriptedMockLLMClient(
        [
            LLMResponse(content="sub answer A", usage=TokenUsage(prompt_tokens=50, completion_tokens=20)),
            LLMResponse(content="sub answer B", usage=TokenUsage(prompt_tokens=30, completion_tokens=10)),
        ]
    )
    sub_mgr = SubagentManager(
        llm=sub_llm,
        tools=ToolRegistry(),
        journal=EventJournal(":memory:"),
        approval_broker=ApprovalBroker(),
    )
    usage_collected = TokenUsage()
    with use_principal(alice):
        with sub_mgr.bind_parent_context(
            session_id="p_a",
            turn_id="t1",
            on_usage=usage_collected.add,
        ):
            res_a = await sub_mgr.delegate(
                task="inspect A",
                profile="researcher",
                mode="continuable",
                subagent_session_id="sub_shared_1",
            )
    assert json.loads(res_a)["status"] == "completed"
    assert usage_collected.total_tokens == 70

    with use_principal(eve):
        with sub_mgr.bind_parent_context(session_id="p_e", turn_id="t2"):
            with pytest.raises(PermissionError):
                await sub_mgr.delegate(
                    task="steal A history",
                    profile="researcher",
                    mode="continuable",
                    subagent_session_id="sub_shared_1",
                )

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 6. OOM Defenses: XLSX ZZZZZZ1 Bomb, DOCX Deep Nesting, XML DOCTYPE, Upload 413
# ---------------------------------------------------------------------------


async def test_oom_defenses_xlsx_sparse_col_docx_depth_xml_doctype_and_streaming_upload_413() -> None:
    # 1. XLSX ZZZZZZ1 sparse column bomb blocked cleanly
    xlsx_buf = io.BytesIO()
    with zipfile.ZipFile(xlsx_buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheets><sheet name="S1" sheetId="1" r:id="rId1" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/></sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>ok</t></is></c><c r="ZZZZZZ1" t="inlineStr"><is><t>boom</t></is></c></row></sheetData></worksheet>',
        )
    with pytest.raises(DocumentParseError):
        DocumentParser.parse_bytes(xlsx_buf.getvalue(), "bomb.xlsx")

    # 2. DOCX deep <w:sdt> nesting raises DocumentParseError (not RecursionError)
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    nested = "".join("<w:sdt><w:sdtContent>" for _ in range(80)) + "<w:p><w:r><w:t>deep</w:t></w:r></w:p>" + "".join("</w:sdtContent></w:sdt>" for _ in range(80))
    docx_buf = io.BytesIO()
    with zipfile.ZipFile(docx_buf, "w") as zf:
        zf.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{nested}</w:body></w:document>')
    with pytest.raises(DocumentParseError):
        DocumentParser.parse_bytes(docx_buf.getvalue(), "deep.docx")

    # 3. XML DOCTYPE / ENTITY injection blocked
    doctype_buf = io.BytesIO()
    with zipfile.ZipFile(doctype_buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            f'<!DOCTYPE foo [<!ENTITY xxe "boom">]><w:document xmlns:w="{ns}"><w:body/></w:document>',
        )
    with pytest.raises(DocumentParseError):
        DocumentParser.parse_bytes(doctype_buf.getvalue(), "xxe.docx")

    # 4. Streaming upload rejects oversized Content-Length immediately with 413
    container = RuntimeContainer(sandbox_provider=SubprocessSandboxProvider())
    await container.startup()
    app = create_app(container=container)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_big = await client.post(
            "/api/v1/rag/upload",
            headers={"Content-Type": "application/json", "Content-Length": str(20 * 1024 * 1024)},
            content=b"{}",
        )
        assert r_big.status_code == 413
    await container.ashutdown()


# ---------------------------------------------------------------------------
# 7. Compaction Anchor Cold-Restart Preservation, Deterministic Embedder & last_seq
# ---------------------------------------------------------------------------


async def test_compaction_anchor_cold_restart_preserves_recent_messages_and_hashing_embedder_is_deterministic(
    tmp_path: Path,
) -> None:
    # 1. Deterministic blake2b HashingSemanticEmbedder
    e1 = HashingSemanticEmbedder(dim=64)
    e2 = HashingSemanticEmbedder(dim=64)
    v1 = (await e1.embed(["SF6 高压断路器闭锁阈值 0.48 MPa"]))[0]
    v2 = (await e2.embed(["SF6 高压断路器闭锁阈值 0.48 MPa"]))[0]
    assert v1 == v2

    # 2. Compaction anchor cold restart preserves recent messages (no orphan assistant!)
    db = tmp_path / "compact_replay.sqlite3"
    j1 = EventJournal(db_path=db)
    llm = ScriptedMockLLMClient(
        [
            LLMResponse(content="回复1 " + ("A" * 160)),
            LLMResponse(content="回复2 " + ("B" * 160)),
            LLMResponse(content="回复3 最终结论"),
        ]
    )
    engine = AgentHarnessEngine(
        llm=llm,
        tools=ToolRegistry(),
        journal=j1,
        config=HarnessConfig(context_compress_threshold=120, keep_recent_messages=2),
    )
    r1 = await engine.run_turn("s_cmp", "问题1 " + ("X" * 140), system_prompt="SYS")
    r2 = await engine.run_turn("s_cmp", "问题2 " + ("Y" * 140), history=r1.messages, system_prompt="SYS")
    r3 = await engine.run_turn("s_cmp", "问题3 核心追问", history=r2.messages, system_prompt="SYS")
    assert r3.final_answer == "回复3 最终结论"
    await j1.aclose()

    # Cold restart journal & reconstruct messages
    j2 = EventJournal(db_path=db)
    rebuilt = await j2.areconstruct_messages("s_cmp", "SYS")
    assert rebuilt is not None
    roles = [m.role for m in rebuilt]
    assert roles[0] == "system"
    assert any(m.role == "user" and "问题3 核心追问" in m.content for m in rebuilt)
    assert any(m.role == "assistant" and "回复3 最终结论" in m.content for m in rebuilt)
    # Never starts non-system messages with an orphan assistant
    non_sys = [m for m in rebuilt if m.role != "system"]
    assert non_sys[0].role == "user"
    await j2.aclose()


# ---------------------------------------------------------------------------
# 8. Cross-Pod QuestionBroker / SteeringQueue / Admission & Scheduler Autostart
# ---------------------------------------------------------------------------


async def test_cross_pod_question_broker_steering_queue_admission_and_scheduler_autostart() -> None:
    coord = InMemoryCoordinationBackend()
    alice = Principal(user_id="alice", tenant_id="t1", roles=frozenset({"member"}))

    # Cross-Pod UserQuestionBroker
    qb_pod1 = UserQuestionBroker(coordination=coord)
    qb_pod2 = UserQuestionBroker(coordination=coord)
    q = qb_pod1.create_question(
        session_id="s_mp",
        turn_id="t1",
        question="选择厂区",
        options=["金山", "南京"],
        owner_user_id="alice",
        tenant_id="t1",
    )
    await qb_pod1.register_pending(q)

    async def _answer_from_pod2() -> None:
        await asyncio.sleep(0.05)
        assert await qb_pod2.asubmit_answer(q.question_id, selected_options=["金山"], principal=alice)

    t = asyncio.create_task(_answer_from_pod2())
    ans = await qb_pod1.wait_for_answer(q, timeout_seconds=3.0)
    await t
    assert ans is not None and ans.selected_options == ["金山"]

    # Cross-Pod TurnSteeringQueue
    sq_pod1 = TurnSteeringQueue(coordination=coord)
    sq_pod2 = TurnSteeringQueue(coordination=coord)
    await sq_pod2.aenqueue_steer("s_mp", "改为查南京厂区", user_id="alice", tenant_id="t1")
    steers = await sq_pod1.adrain_steers("s_mp")
    assert len(steers) == 1 and steers[0].content == "改为查南京厂区"

    # Cross-Pod SessionAdmissionController
    adm1 = SessionAdmissionController(max_global_active_turns=4, max_tenant_active_turns=1, coordination=coord)
    adm2 = SessionAdmissionController(max_global_active_turns=4, max_tenant_active_turns=1, coordination=coord)
    await adm1.acquire("s1", tenant_id="t1")
    with pytest.raises(Exception):
        await adm2.acquire("s2", tenant_id="t1")
    await adm1.release("s1", tenant_id="t1")

    # RuntimeContainer.startup() MUST start rt.scheduler background loop automatically!
    container = RuntimeContainer(sandbox_provider=SubprocessSandboxProvider())
    await container.startup()
    assert container.scheduler._bg_task is not None and not container.scheduler._bg_task.done()
    await container.ashutdown()


# ---------------------------------------------------------------------------
# 9. Plugin Microkernel v2 (Topological Mount + Cycles) & ControlPlaneStore Cold Restart
# ---------------------------------------------------------------------------


async def test_plugin_microkernel_v2_toposort_cycle_detection_and_control_plane_store_persistence(
    tmp_path: Path,
) -> None:
    order: list[str] = []

    class _BasePlugin(HarnessPlugin):
        name = "base_p"

        async def install(self, ctx: PluginContext) -> None:
            order.append(self.name)
            ctx.provide("base_svc", {"ok": True})

    class _ChildPlugin(HarnessPlugin):
        name = "child_p"
        requires = ("base_p",)

        async def install(self, ctx: PluginContext) -> None:
            assert ctx.get("base_svc")["ok"] is True
            order.append(self.name)

    ctx = PluginContext()
    # Provide Child BEFORE Base — mount_all MUST topologically sort Base -> Child!
    mounted = await ctx.mount_all([_ChildPlugin(), _BasePlugin()])
    assert mounted == ["base_p", "child_p"]
    assert order == ["base_p", "child_p"]

    # Circular dependency MUST raise ValueError
    class _CycA(HarnessPlugin):
        name = "cyc_a"
        requires = ("cyc_b",)

        async def install(self, ctx: PluginContext) -> None:
            pass

    class _CycB(HarnessPlugin):
        name = "cyc_b"
        requires = ("cyc_a",)

        async def install(self, ctx: PluginContext) -> None:
            pass

    with pytest.raises(ValueError, match="[Cc]ircular"):
        await PluginContext().mount_all([_CycA(), _CycB()])

    # ControlPlaneStore cold-restart persistence of dynamic ACP policy, topic rule & skill status!
    cp_db = tmp_path / "control_plane.sqlite3"
    admin_p = Principal(user_id="root", tenant_id="default", roles=frozenset({"admin"}))
    auth = AuthManager(mode="enforce", jwt_secret="cp-persist-secret-0123456789", api_keys={"ka": admin_p})

    c1 = RuntimeContainer(
        auth_manager=auth,
        control_plane_db_path=cp_db,
        sandbox_provider=SubprocessSandboxProvider(),
    )
    await c1.startup()
    app1 = create_app(container=c1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://testserver") as client:
        assert (
            await client.post(
                "/api/v1/admin/policies/rules",
                headers={"X-API-Key": "ka"},
                json={"id": "persisted_deny_rule", "action": "deny", "tools": ["run_python_sandbox"], "reason": "freeze"},
            )
        ).status_code == 200
        assert (
            await client.post(
                "/api/v1/admin/topics",
                headers={"X-API-Key": "ka"},
                json={"rule_id": "persisted_topic_1", "action": "block", "keywords": ["gambling"]},
            )
        ).status_code == 200
        assert (
            await client.patch(
                "/api/v1/skills/data_analysis/status",
                headers={"X-API-Key": "ka"},
                json={"status": "deprecated"},
            )
        ).status_code == 200
    await c1.ashutdown()

    # Cold restart into a brand-new container pointing at the same ControlPlaneStore SQLite DB
    c2 = RuntimeContainer(
        auth_manager=auth,
        control_plane_db_path=cp_db,
        sandbox_provider=SubprocessSandboxProvider(),
    )
    await c2.startup()
    assert any(r["id"] == "persisted_deny_rule" for r in c2.policy_engine.list_rules())
    assert any(r.rule_id == "persisted_topic_1" for r in c2.topic_guard.rules)
    da_skill = next(s for s in c2.skill_router.list_skills() if s.name == "data_analysis")
    assert da_skill.status == "deprecated"
    await c2.ashutdown()


# ---------------------------------------------------------------------------
# 10. Reference Plugin: WebhookNotifierPlugin Router, UI Manifest, SSRF & Persistence
# ---------------------------------------------------------------------------


async def test_webhook_notifier_reference_plugin_router_ui_manifest_ssrf_and_persistence(
    tmp_path: Path,
) -> None:
    cp_db = tmp_path / "webhook_cp.sqlite3"
    received: list[tuple[dict[str, str], dict[str, Any]]] = []

    def _hook_handler(req: httpx.Request) -> httpx.Response:
        received.append(
            ({k.lower(): v for k, v in req.headers.items()}, json.loads(req.content.decode("utf-8")))
        )
        return httpx.Response(200, json={"ok": True})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(_hook_handler))
    plugin = WebhookNotifierPlugin(http_client=mock_http, resolve_dns=False)

    admin_p = Principal(user_id="root", tenant_id="default", roles=frozenset({"admin"}))
    member_p = Principal(user_id="mem", tenant_id="plant_a", roles=frozenset({"member"}))
    auth = AuthManager(
        mode="enforce",
        jwt_secret="webhook-plugin-secret-0123456789",
        api_keys={"ka": admin_p, "km": member_p},
    )
    c1 = RuntimeContainer(
        auth_manager=auth,
        control_plane_db_path=cp_db,
        sandbox_provider=SubprocessSandboxProvider(),
        include_builtin_webhook_plugin=False,
        extra_plugins=[plugin],
    )
    await c1.startup()
    app1 = create_app(container=c1)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app1), base_url="http://testserver") as client:
        # 1. /api/v1/ui/manifest exposes WebhookNotifierPlugin admin tab dynamically
        r_man = await client.get("/api/v1/ui/manifest", headers={"X-API-Key": "ka"})
        assert r_man.status_code == 200
        assert r_man.json()["version"] == "0.6.0"
        assert any(p.get("plugin") == "webhook_notifier" for p in r_man.json()["plugins"])

        # 2. Non-admin blocked (403)
        assert (await client.get("/api/v1/plugins/webhooks", headers={"X-API-Key": "km"})).status_code == 403

        # 3. SSRF loopback webhook URL rejected (400)
        r_ssrf = await client.post(
            "/api/v1/plugins/webhooks",
            headers={"X-API-Key": "ka"},
            json={"name": "evil", "url": "https://127.0.0.1/hook"},
        )
        assert r_ssrf.status_code == 400

        # 4. Valid HTTPS webhook created, HMAC-signed test delivered, and secret never leaked
        r_create = await client.post(
            "/api/v1/plugins/webhooks",
            headers={"X-API-Key": "ka"},
            json={
                "name": "Ops Alert Bot",
                "url": "https://hooks.example.com/pyharness",
                "events": "approval_required,security_alert",
                "secret": "whsec_demo_123",
            },
        )
        assert r_create.status_code == 200
        wh = r_create.json()["webhook"]
        assert wh["has_secret"] is True
        assert "secret" not in wh
        wh_id = wh["webhook_id"]

        r_test = await client.post(
            f"/api/v1/plugins/webhooks/{wh_id}/test",
            headers={"X-API-Key": "ka"},
        )
        assert r_test.status_code == 200
        assert r_test.json()["ok"] is True
        assert len(received) == 1
        hdrs, payload = received[0]
        assert hdrs["x-pyharness-event"] == "test"
        assert hdrs["x-pyharness-signature"].startswith("sha256=")

    await c1.ashutdown()
    await mock_http.aclose()

    # 5. Cold restart restores persisted webhook from ControlPlaneStore
    c2 = RuntimeContainer(
        auth_manager=auth,
        control_plane_db_path=cp_db,
        sandbox_provider=SubprocessSandboxProvider(),
    )
    await c2.startup()
    restored = c2.plugin_context.get("webhook_notifier").list_subscriptions(is_admin=True)
    assert any(w["webhook_id"] == wh_id and w["name"] == "Ops Alert Bot" for w in restored)
    await c2.ashutdown()
