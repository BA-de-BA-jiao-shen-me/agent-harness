from __future__ import annotations

import asyncio
import base64
import io
import json
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest

from pyharness import cli as pyharness_cli
from pyharness.api.deps import RuntimeContainer
from pyharness.api.main import create_app
from pyharness.runtime import (
    ActiveTurnContext,
    AgentHarnessEngine,
    EventJournal,
    InMemoryArtifactStore,
    LLMResponse,
    ScheduledTaskManager,
    ScheduledTaskSpec,
    ScriptedMockLLMClient,
    ToolRegistry,
    use_turn_context,
)
from pyharness.sandbox import PythonSandbox, SandboxSecurityError, SubprocessSandboxProvider
from pyharness.security import AuthManager, Principal


def _build_sample_docx_bytes() -> bytes:
    doc_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
      <w:body>
        <w:p>
          <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
          <w:r><w:t>锅炉防爆巡检规范</w:t></w:r>
        </w:p>
        <w:p>
          <w:r><w:t>蒸汽锅炉运行压力超过 3.85 MPa 时必须立即泄压。</w:t></w:r>
        </w:p>
        <w:tbl>
          <w:tr>
            <w:tc><w:p><w:r><w:t>指标</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>阈值</w:t></w:r></w:p></w:tc>
          </w:tr>
          <w:tr>
            <w:tc><w:p><w:r><w:t>最高允许压力</w:t></w:r></w:p></w:tc>
            <w:tc><w:p><w:r><w:t>3.85 MPa</w:t></w:r></w:p></w:tc>
          </w:tr>
        </w:tbl>
      </w:body>
    </w:document>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
    return buf.getvalue()


def _build_sample_xlsx_bytes() -> bytes:
    wb_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
              xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <sheets>
        <sheet name="泵组台账" sheetId="1" r:id="rId1"/>
      </sheets>
    </workbook>"""
    rels_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
      <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
    </Relationships>"""
    ss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="4" uniqueCount="4">
      <si><t>设备编号</t></si>
      <si><t>额定扬程</t></si>
      <si><t>PUMP-901</t></si>
      <si><t>128米</t></si>
    </sst>"""
    sheet_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <sheetData>
        <row r="1">
          <c r="A1" t="s"><v>0</v></c>
          <c r="B1" t="s"><v>1</v></c>
        </row>
        <row r="2">
          <c r="A2" t="s"><v>2</v></c>
          <c r="B2" t="s"><v>3</v></c>
        </row>
      </sheetData>
    </worksheet>"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", wb_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", rels_xml.encode("utf-8"))
        zf.writestr("xl/sharedStrings.xml", ss_xml.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml.encode("utf-8"))
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 1. Built-in Zero-Node Enterprise Web Software UI & PWA Manifest Hosting
# ---------------------------------------------------------------------------


async def test_embedded_zero_node_web_software_ui_and_pwa_manifest() -> None:
    container = RuntimeContainer()
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_root = await client.get("/")
        assert r_root.status_code == 200
        assert "text/html" in r_root.headers["content-type"]
        assert "PyHarness" in r_root.text

        r_ui = await client.get("/ui")
        assert r_ui.status_code == 200
        assert "/ui/app.js" in r_ui.text

        r_js = await client.get("/ui/app.js")
        assert r_js.status_code == 200
        assert "javascript" in r_js.headers["content-type"]

        r_css = await client.get("/ui/styles.css")
        assert r_css.status_code == 200
        assert "text/css" in r_css.headers["content-type"]

        r_manifest = await client.get("/manifest.webmanifest")
        assert r_manifest.status_code == 200
        mdata = r_manifest.json()
        assert mdata["display"] == "standalone"

        # Path traversal attempt MUST be rejected
        r_trav = await client.get("/ui/..%2Fapi%2Fmain.py")
        assert r_trav.status_code in {400, 404}

        r_health = await client.get("/health")
        assert r_health.json()["version"] == "0.5.0"
        assert r_health.json()["ui_available"] is True

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 2. Password Login, Pre-seeded Demo Accounts & Four-Eyes SoD Workflow
# ---------------------------------------------------------------------------


async def test_demo_accounts_login_jwt_and_four_eyes_sod_workflow() -> None:
    # Enforce mode MUST NOT expose demo accounts
    strict_auth = AuthManager(mode="enforce", jwt_secret="strict-sec")
    assert strict_auth.list_demo_accounts() == []

    # Dev mode pre-seeds admin / supervisor / analyst for interactive RBAC & SoD
    container = RuntimeContainer(enforce_four_eyes=True)
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_demos = await client.get("/api/v1/auth/demo-accounts")
        assert r_demos.status_code == 200
        demo_data = r_demos.json()
        assert demo_data["enabled"] is True
        usernames = {a["username"] for a in demo_data["accounts"]}
        assert {"admin", "supervisor", "analyst"}.issubset(usernames)

        # Invalid password rejected with 401
        r_bad = await client.post(
            "/api/v1/auth/login",
            json={"username": "analyst", "password": "wrong-password"},
        )
        assert r_bad.status_code == 401

        # Analyst & Supervisor log in via password -> receive real HS256 JWTs
        r_ana = await client.post(
            "/api/v1/auth/login",
            json={"username": "analyst", "password": "analyst123"},
        )
        assert r_ana.status_code == 200
        ana_jwt = r_ana.json()["access_token"]
        assert r_ana.json()["principal"]["user_id"] == "alice_analyst"

        r_sup = await client.post(
            "/api/v1/auth/login",
            json={"username": "supervisor", "password": "sup123"},
        )
        assert r_sup.status_code == 200
        sup_jwt = r_sup.json()["access_token"]
        assert r_sup.json()["principal"]["user_id"] == "bob_supervisor"

        r_me = await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {ana_jwt}"}
        )
        assert r_me.status_code == 200
        assert r_me.json()["principal"]["user_id"] == "alice_analyst"

        # Four-Eyes SoD end-to-end: analyst triggers high-risk alert -> self-approve fails (403) -> supervisor approves (200)
        sod_codes: dict[str, int] = {}

        async def _sod_reviewer() -> None:
            for _ in range(50):
                await asyncio.sleep(0.02)
                r_ap = await client.get(
                    "/api/v1/approvals?session_id=s_demo_sod",
                    headers={"Authorization": f"Bearer {sup_jwt}"},
                )
                pending = r_ap.json()["pending"]
                if pending:
                    aid = pending[0]["approval_id"]
                    r_self = await client.post(
                        f"/api/v1/approvals/{aid}/resolve",
                        headers={"Authorization": f"Bearer {ana_jwt}"},
                        json={"approved": True, "note": "self"},
                    )
                    sod_codes["self"] = r_self.status_code

                    r_ok = await client.post(
                        f"/api/v1/approvals/{aid}/resolve",
                        headers={"Authorization": f"Bearer {sup_jwt}"},
                        json={"approved": True, "note": "Verified by plant_a supervisor"},
                    )
                    sod_codes["supervisor"] = r_ok.status_code
                    return
            raise AssertionError("Pending approval not observed")

        rev_task = asyncio.create_task(_sod_reviewer())
        r_chat = await client.post(
            "/api/v1/chat/stream",
            headers={"Authorization": f"Bearer {ana_jwt}"},
            json={"session_id": "s_demo_sod", "message": "立即发送紧急告警通知"},
        )
        await rev_task
        assert r_chat.status_code == 200
        assert sod_codes == {"self": 403, "supervisor": 200}

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 3. Sessions & Projects CRUD, Multi-Turn History Replay & Tenant Isolation
# ---------------------------------------------------------------------------


async def test_sessions_projects_crud_messages_and_cross_tenant_isolation() -> None:
    alice = Principal(user_id="alice", tenant_id="corp_a", roles=frozenset({"member"}))
    eve = Principal(user_id="eve", tenant_id="corp_b", roles=frozenset({"member"}))
    auth = AuthManager(mode="enforce", jwt_secret="sess-sec", api_keys={"ka": alice, "ke": eve})

    llm = ScriptedMockLLMClient(
        [
            LLMResponse(content="第一轮回答：设备状态正常。"),
            LLMResponse(content="第二轮回答：已核查压力趋势。"),
        ]
    )
    container = RuntimeContainer(auth_manager=auth, llm=llm)
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        r_proj = await client.post(
            "/api/v1/projects",
            headers={"X-API-Key": "ka"},
            json={"project_id": "proj_ops", "name": "运维分析项目", "description": "Plant A ops"},
        )
        assert r_proj.status_code == 200
        assert r_proj.json()["name"] == "运维分析项目"

        r_projs = await client.get("/api/v1/projects", headers={"X-API-Key": "ka"})
        assert any(p["project_id"] == "proj_ops" for p in r_projs.json()["projects"])

        # Two turns in the same session under proj_ops
        for q in ("检查金山石化压力表", "补充对比昨日压力趋势"):
            r_c = await client.post(
                "/api/v1/chat/stream",
                headers={"X-API-Key": "ka"},
                json={"session_id": "sess_crud_1", "message": q, "project_id": "proj_ops"},
            )
            assert r_c.status_code == 200

        # List sessions with project & search filter
        r_list = await client.get(
            "/api/v1/sessions?project_id=proj_ops&search=金山石化",
            headers={"X-API-Key": "ka"},
        )
        assert r_list.status_code == 200
        sessions = r_list.json()["sessions"]
        assert len(sessions) == 1
        assert sessions[0]["session_id"] == "sess_crud_1"
        assert "检查金山石化压力表" in sessions[0]["title"]
        assert sessions[0]["event_count"] >= 4

        # Fetch multi-turn conversation bubbles via /messages
        r_msgs = await client.get(
            "/api/v1/sessions/sess_crud_1/messages",
            headers={"X-API-Key": "ka"},
        )
        assert r_msgs.status_code == 200
        msgs = r_msgs.json()["messages"]
        assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
        assert "第一轮回答" in msgs[1]["content"]
        assert "第二轮回答" in msgs[3]["content"]

        # Rename session
        r_patch = await client.patch(
            "/api/v1/sessions/sess_crud_1",
            headers={"X-API-Key": "ka"},
            json={"title": "金山石化专项排查"},
        )
        assert r_patch.status_code == 200
        assert r_patch.json()["title"] == "金山石化专项排查"

        # Cross-tenant Eve cannot read, rename, or delete Alice's session
        assert (
            await client.get("/api/v1/sessions/sess_crud_1/messages", headers={"X-API-Key": "ke"})
        ).status_code == 403
        assert (
            await client.patch(
                "/api/v1/sessions/sess_crud_1",
                headers={"X-API-Key": "ke"},
                json={"title": "hijack"},
            )
        ).status_code == 403
        assert (
            await client.delete("/api/v1/sessions/sess_crud_1", headers={"X-API-Key": "ke"})
        ).status_code == 403

        # Owner deletes session cleanly
        r_del = await client.delete(
            "/api/v1/sessions/sess_crud_1",
            headers={"X-API-Key": "ka"},
        )
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] is True

        r_after = await client.get("/api/v1/sessions?project_id=proj_ops", headers={"X-API-Key": "ka"})
        assert r_after.json()["sessions"] == []

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 4. Multi-Format Document Upload (CSV JSON + DOCX/XLSX Multipart) & KB CRUD
# ---------------------------------------------------------------------------


async def test_multiformat_document_upload_docx_xlsx_csv_and_kb_crud_acl() -> None:
    alice = Principal(user_id="alice", tenant_id="plant_a", roles=frozenset({"member"}))
    eve = Principal(user_id="eve", tenant_id="plant_b", roles=frozenset({"member"}))
    auth = AuthManager(mode="enforce", jwt_secret="kb-sec", api_keys={"ka": alice, "ke": eve})

    container = RuntimeContainer(auth_manager=auth)
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Upload CSV via Base64 JSON
        csv_bytes = "设备,电压等级,告警值\nTR-01,220kV,92℃\n".encode("utf-8")
        r_csv = await client.post(
            "/api/v1/rag/upload",
            headers={"X-API-Key": "ka"},
            json={
                "filename": "transformers.csv",
                "content_base64": base64.b64encode(csv_bytes).decode("ascii"),
            },
        )
        assert r_csv.status_code == 200
        assert r_csv.json()["format"] == "csv"
        csv_doc_id = r_csv.json()["doc_id"]

        # 2. Upload real DOCX via multipart/form-data (zero python-multipart stdlib parser!)
        docx_bytes = _build_sample_docx_bytes()
        r_docx = await client.post(
            "/api/v1/rag/upload",
            headers={"X-API-Key": "ka"},
            files={
                "file": (
                    "boiler_safety.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert r_docx.status_code == 200
        assert r_docx.json()["format"] == "docx"
        docx_doc_id = r_docx.json()["doc_id"]

        # 3. Upload real XLSX via multipart/form-data
        xlsx_bytes = _build_sample_xlsx_bytes()
        r_xlsx = await client.post(
            "/api/v1/rag/upload",
            headers={"X-API-Key": "ka"},
            files={
                "file": (
                    "pumps.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert r_xlsx.status_code == 200
        assert r_xlsx.json()["format"] == "xlsx"

        # Verify DOCX & XLSX contents are searchable by Alice
        r_s1 = await client.post(
            "/api/v1/rag/search",
            headers={"X-API-Key": "ka"},
            json={"query": "锅炉运行压力最高允许压力 3.85 MPa", "top_k": 2},
        )
        assert "3.85 MPa" in r_s1.json()["hits"][0]["parent_context"]

        r_s2 = await client.post(
            "/api/v1/rag/search",
            headers={"X-API-Key": "ka"},
            json={"query": "PUMP-901 额定扬程", "top_k": 2},
        )
        assert "128米" in r_s2.json()["hits"][0]["parent_context"]

        # Verify tenant ACL on list_documents & delete_document
        alice_docs = (await client.get("/api/v1/rag/documents", headers={"X-API-Key": "ka"})).json()[
            "documents"
        ]
        eve_docs = (await client.get("/api/v1/rag/documents", headers={"X-API-Key": "ke"})).json()[
            "documents"
        ]
        assert any(d["doc_id"] == docx_doc_id for d in alice_docs)
        assert not any(d["doc_id"] == docx_doc_id for d in eve_docs)

        # Eve cannot delete Alice's doc; Alice cannot delete builtin public doc (`demo_manual`)
        assert (
            await client.delete(f"/api/v1/rag/documents/{docx_doc_id}", headers={"X-API-Key": "ke"})
        ).status_code == 403
        assert (
            await client.delete("/api/v1/rag/documents/demo_manual", headers={"X-API-Key": "ka"})
        ).status_code == 403

        # Alice deletes her own CSV doc -> immediately gone from list & search
        r_del = await client.delete(
            f"/api/v1/rag/documents/{csv_doc_id}", headers={"X-API-Key": "ka"}
        )
        assert r_del.status_code == 200
        alice_docs_after = (
            await client.get("/api/v1/rag/documents", headers={"X-API-Key": "ka"})
        ).json()["documents"]
        assert not any(d["doc_id"] == csv_doc_id for d in alice_docs_after)

        # Unsupported or missing pypdf returns clean 400
        r_pdf = await client.post(
            "/api/v1/rag/upload",
            headers={"X-API-Key": "ka"},
            json={"filename": "scan.pdf", "content_base64": base64.b64encode(b"%PDF-1.4").decode()},
        )
        assert r_pdf.status_code == 400
        assert "pypdf" in r_pdf.json()["detail"].lower()

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 5. Session Sandbox Workspace Files + CSV UTF-8 Execution & AST Isolation
# ---------------------------------------------------------------------------


async def test_session_workspace_file_staging_csv_sandbox_and_security() -> None:
    container = RuntimeContainer(sandbox_provider=SubprocessSandboxProvider())
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        csv_text = "厂区,停机分钟\n上海金山,45\n上海金山,35\n江苏南京,20\n"
        r_up = await client.post(
            "/api/v1/sessions/sess_ws/files",
            json={"filename": "downtime.csv", "content_text": csv_text},
        )
        assert r_up.status_code == 200
        assert r_up.json()["filename"] == "downtime.csv"

        r_ls = await client.get("/api/v1/sessions/sess_ws/files")
        assert r_ls.json()["files"][0]["filename"] == "downtime.csv"

        # Execute Python code reading `WORKSPACE_FILES['downtime.csv']` via `import csv`
        code = (
            "import csv\n"
            "rows = list(csv.DictReader(WORKSPACE_FILES['downtime.csv'].splitlines()))\n"
            "totals = {}\n"
            "for r in rows:\n"
            "    totals[r['厂区']] = totals.get(r['厂区'], 0) + int(r['停机分钟'])\n"
            "result = totals\n"
        )
        with use_turn_context(ActiveTurnContext(session_id="sess_ws", turn_id="t_ws")):
            raw_out = json.loads(await container.python_sandbox.arun(code))
        assert raw_out["result"] == {"上海金山": 80, "江苏南京": 20}

        # Security invariants MUST remain 100% enforced (`import io` and `_` attrs still blocked!)
        sb = PythonSandbox(provider=SubprocessSandboxProvider())
        with pytest.raises(SandboxSecurityError):
            await sb.arun("import io\nresult = io.StringIO('x').getvalue()")
        with pytest.raises(SandboxSecurityError):
            await sb.arun("import csv\nresult = csv.__builtins__")

    await container.ashutdown()


# ---------------------------------------------------------------------------
# 6. Admin Control Plane Hot APIs, Dynamic MCP & Persistent SQLite Scheduler
# ---------------------------------------------------------------------------


async def test_admin_control_plane_hot_apis_dynamic_mcp_and_persistent_scheduler(
    tmp_path: Path,
) -> None:
    admin_p = Principal(user_id="root_admin", tenant_id="default", roles=frozenset({"admin"}))
    member_p = Principal(user_id="regular_u", tenant_id="plant_a", roles=frozenset({"member"}))
    auth = AuthManager(
        mode="enforce",
        jwt_secret="admin-sec",
        api_keys={"k_admin": admin_p, "k_member": member_p},
    )

    sched_db = tmp_path / "scheduler.sqlite3"
    container = RuntimeContainer(
        auth_manager=auth,
        llm=ScriptedMockLLMClient([LLMResponse(content="自动巡检报告：一切正常。")]),
        scheduler_db_path=sched_db,
    )
    await container.startup()
    app = create_app(container=container)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Non-admin member blocked (403) from Admin control-plane reads & writes
        assert (await client.get("/api/v1/admin/overview", headers={"X-API-Key": "k_member"})).status_code == 403
        assert (
            await client.patch(
                "/api/v1/skills/data_analysis/status",
                headers={"X-API-Key": "k_member"},
                json={"status": "deprecated"},
            )
        ).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/topics",
                headers={"X-API-Key": "k_member"},
                json={"rule_id": "t1", "action": "block", "keywords": ["spam"]},
            )
        ).status_code == 403

        # 2. Admin overview & tools catalog
        r_ov = await client.get("/api/v1/admin/overview", headers={"X-API-Key": "k_admin"})
        assert r_ov.status_code == 200
        assert r_ov.json()["version"] == "0.5.0"
        assert r_ov.json()["tools_count"] >= 8

        # 3. Hot Skill lifecycle transition (published -> deprecated -> published)
        r_dep = await client.patch(
            "/api/v1/skills/data_analysis/status",
            headers={"X-API-Key": "k_admin"},
            json={"status": "deprecated"},
        )
        assert r_dep.status_code == 200 and r_dep.json()["status"] == "deprecated"
        assert container.skill_router.select_for_query("写 SQL 统计停机") == []
        await client.patch(
            "/api/v1/skills/data_analysis/status",
            headers={"X-API-Key": "k_admin"},
            json={"status": "published"},
        )

        # 4. Hot ACP Policy rule add & delete
        r_pol = await client.post(
            "/api/v1/admin/policies/rules",
            headers={"X-API-Key": "k_admin"},
            json={
                "id": "hot_deny_test",
                "action": "deny",
                "mode": "enforce",
                "tools": ["run_python_sandbox"],
                "roles": ["member"],
                "reason": "Temporarily frozen",
            },
        )
        assert r_pol.status_code == 200
        r_pols = await client.get("/api/v1/admin/policies", headers={"X-API-Key": "k_admin"})
        assert any(r["id"] == "hot_deny_test" for r in r_pols.json()["rules"])
        assert (
            await client.delete(
                "/api/v1/admin/policies/rules/hot_deny_test", headers={"X-API-Key": "k_admin"}
            )
        ).status_code == 200

        # 5. Hot Topic Admission rule add -> live 403 block -> delete
        r_top = await client.post(
            "/api/v1/admin/topics",
            headers={"X-API-Key": "k_admin"},
            json={
                "rule_id": "block_lottery",
                "action": "block",
                "keywords": ["双色球预测"],
                "reason": "Out of enterprise scope",
            },
        )
        assert r_top.status_code == 200
        r_blk = await client.post(
            "/api/v1/chat/stream",
            headers={"X-API-Key": "k_member"},
            json={"session_id": "s_hot_topic", "message": "帮我做双色球预测"},
        )
        assert r_blk.status_code == 403
        assert (
            await client.delete("/api/v1/admin/topics/block_lottery", headers={"X-API-Key": "k_admin"})
        ).status_code == 200

        # 6. Zero-Trust Credential Target creation NEVER echoes `secret_value`
        r_cred = await client.post(
            "/api/v1/admin/credentials/targets",
            headers={"X-API-Key": "k_admin"},
            json={
                "name": "jira_prod",
                "secret_value": "jira-ultra-secret-xyz",
                "allowed_hosts": ["jira.corp.example.com"],
            },
        )
        assert r_cred.status_code == 200
        assert "jira-ultra-secret-xyz" not in r_cred.text
        r_creds = await client.get(
            "/api/v1/admin/credentials/targets", headers={"X-API-Key": "k_admin"}
        )
        assert any(t["name"] == "jira_prod" for t in r_creds.json()["targets"])
        assert "jira-ultra-secret-xyz" not in r_creds.text

        # 7. Dynamic Streamable HTTP MCP Server mounting via mock transport
        def _mcp_handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            method = body.get("method")
            req_id = body.get("id")
            if method == "initialize":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}},
                    },
                    headers={"Mcp-Session-Id": "mcp_sess_99"},
                )
            if method == "notifications/initialized":
                return httpx.Response(202)
            if method == "tools/list":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "tools": [
                                {
                                    "name": "query_erp",
                                    "description": "Query ERP orders",
                                    "inputSchema": {"type": "object", "properties": {}},
                                    "annotations": {"riskLevel": "low"},
                                }
                            ]
                        },
                    },
                )
            return httpx.Response(404)

        mock_mcp_http = httpx.AsyncClient(transport=httpx.MockTransport(_mcp_handler))
        entry = await container.register_http_mcp_server(
            name="erp_gateway",
            http_endpoint="https://mcp.erp.internal/rpc",
            http_client=mock_mcp_http,
        )
        assert entry["tools_mounted"] == ["mcp_erp_gateway_query_erp"]
        r_mcps = await client.get("/api/v1/admin/mcp/servers", headers={"X-API-Key": "k_admin"})
        assert any(s["name"] == "erp_gateway" for s in r_mcps.json()["servers"])
        await mock_mcp_http.aclose()

        # 8. SQLite Persistent ScheduledTaskManager survives complete restart!
        r_task = await client.post(
            "/api/v1/tasks/scheduled",
            headers={"X-API-Key": "k_admin"},
            json={
                "name": "nightly_health",
                "prompt": "巡检夜间设备状态",
                "cron_expr": "0 2 * * *",
            },
        )
        assert r_task.status_code == 200
        tid = r_task.json()["task_id"]
        r_run = await client.post(
            f"/api/v1/tasks/scheduled/{tid}/run", headers={"X-API-Key": "k_admin"}
        )
        assert r_run.status_code == 200
        art_id = r_run.json()["artifact_id"]

    await container.ashutdown()

    # Simulate cold restart reading the SAME SQLite scheduler DB file!
    restarted = ScheduledTaskManager(
        engine=AgentHarnessEngine(llm=ScriptedMockLLMClient([]), tools=ToolRegistry()),
        journal=EventJournal(":memory:"),
        artifact_store=InMemoryArtifactStore(),
        db_path=sched_db,
    )
    restored_task = restarted.get_task(tid)
    assert restored_task is not None
    assert restored_task.name == "nightly_health"
    assert restored_task.run_count == 1
    assert restored_task.last_artifact_id == art_id
    assert len(restarted.list_runs(task_id=tid)) == 1
    restarted.close()


# ---------------------------------------------------------------------------
# 7. CLI Launcher (`pyharness serve --app` / `status`) & Tauri v2 Scaffold
# ---------------------------------------------------------------------------


def test_cli_status_app_window_launcher_and_tauri_scaffold(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # 1. `pyharness status` prints formatted summary
    def _fake_get(url: str, timeout: float = 5.0) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "version": "0.5.0",
                "profile": "enterprise",
                "auth_mode": "dev_anonymous",
                "artifact_store": "memory",
                "mounted_plugins": ["security_control_plane", "context_and_resilience"],
                "tools_loaded": ["rag_search", "query_sql_readonly"],
                "skill_readiness": [{"skill_name": "data_analysis", "ready": True, "missing_tools": []}],
            },
        )

    monkeypatch.setattr(httpx, "get", _fake_get)
    rc = pyharness_cli.main(["status", "--url", "http://127.0.0.1:8000"])
    assert rc == 0
    captured = capsys.readouterr().out
    assert "0.5.0" in captured
    assert "1/1 ready" in captured

    # 2. `_launch_ui_window(..., app_mode=True)` prefers frameless Chromium/Edge `--app=`
    launched_cmds: list[list[str]] = []

    class _FakeProc:
        pass

    monkeypatch.setattr(pyharness_cli, "_find_chromium_app_binary", lambda: "msedge.exe")
    monkeypatch.setattr(
        pyharness_cli.subprocess,
        "Popen",
        lambda cmd, **_kw: (launched_cmds.append(cmd), _FakeProc())[1],
    )
    mode = pyharness_cli._launch_ui_window("http://127.0.0.1:8000/", app_mode=True)
    assert mode == "app_window"
    assert launched_cmds == [["msedge.exe", "--app=http://127.0.0.1:8000/"]]

    # Fallback to browser when Chromium/Edge unavailable
    opened_urls: list[str] = []
    monkeypatch.setattr(pyharness_cli, "_find_chromium_app_binary", lambda: None)
    monkeypatch.setattr(pyharness_cli.webbrowser, "open", lambda u: opened_urls.append(u))
    assert pyharness_cli._launch_ui_window("http://127.0.0.1:8000/", app_mode=True) == "browser"
    assert opened_urls == ["http://127.0.0.1:8000/"]

    # 3. Validate Tauri v2 desktop scaffold JSON
    tauri_conf_path = (
        Path(__file__).resolve().parent.parent / "desktop" / "src-tauri" / "tauri.conf.json"
    )
    tauri_conf = json.loads(tauri_conf_path.read_text(encoding="utf-8"))
    assert tauri_conf["productName"] == "PyHarness Enterprise"
    assert tauri_conf["version"] == "0.5.0"
