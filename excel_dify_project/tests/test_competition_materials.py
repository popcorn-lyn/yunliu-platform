from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_ROOT = REPO_ROOT / "docs"


def read_doc(name: str) -> str:
    return (DOCS_ROOT / name).read_text(encoding="utf-8")


def test_pitch_deck_outline_covers_judging_storyline():
    content = read_doc("PITCH_DECK_OUTLINE.md")

    assert "## 1. 封面" in content
    assert "## 12. 落地价值与收尾" in content
    assert "mermaid" in content
    assert "平台智能体" in content
    assert "插件/API" in content
    assert "安全与权限" in content
    assert "工程支撑" in content
    assert "演示路线" in content


def test_defense_script_contains_timed_sections_and_security_answers():
    content = read_doc("DEFENSE_SCRIPT.md")

    assert "8 分钟" in content
    assert "0:00-0:40" in content
    assert "7:30-8:00" in content
    assert "现场追问速答" in content
    assert "API token" in content
    assert "publication_approval.publish_allowed" in content
    assert "审计" in content
    assert "不会。核心数字来自后端确定性统计" in content


def test_final_delivery_checklist_covers_release_safety():
    content = read_doc("FINAL_DELIVERY_CHECKLIST.md")

    assert "./scripts/check.sh" in content
    assert "ZHIFUTONG_API_TOKEN" in content
    assert "Docker" in content
    assert "Dify" in content
    assert "init_platform_evidence.py" in content
    assert "platform_evidence_report.py" in content
    assert "audit_deployment_config.py" in content
    assert "prepare_platform_operator_pack.py" in content
    assert "final_product_gate.py" in content
    assert "verify_final_artifacts.py" in content
    assert "export_platform_setup_bundle.py" in content
    assert "validate_training_alignment.py" in content
    assert "--require-remote-smoke" in content
    assert "脱敏样例" in content
    assert "仍待生产化" in content
    assert "不上传真实学生就业明细" in content


def test_competition_package_links_all_core_materials():
    content = read_doc("COMPETITION_PACKAGE.md")

    expected_docs = [
        "PLATFORM_AGENT_BUILD_GUIDE.md",
        "PLATFORM_CONFIGURATION_CHECKLIST.md",
        "PLATFORM_SETUP_PACKAGE.md",
        "PLATFORM_OPERATOR_PACK.md",
        "PLATFORM_ACCEPTANCE_EVIDENCE.md",
        "PLATFORM_READINESS.md",
        "PLATFORM_REMOTE_SMOKE.md",
        "PLATFORM_IDENTITY_GATEWAY.md",
        "PLATFORM_TRAINING_ALIGNMENT.md",
        "FINAL_PRODUCT_GATE.md",
        "PLATFORM_PLUGIN_SPEC.md",
        "training_alignment.json",
        "openapi.json",
        "identity_gateway_contract.json",
        "knowledge_base_manifest.json",
        "release_manifest.json",
        "PROJECT_BRIEF.md",
        "DEMO_SCRIPT.md",
        "PITCH_DECK_OUTLINE.md",
        "DEFENSE_SCRIPT.md",
        "FINAL_DELIVERY_CHECKLIST.md",
        "HANDOVER.md",
        "ARCHITECTURE.md",
        "SECURITY_BASELINE.md",
        "DEPLOYMENT.md",
        "WORKFLOW_BLUEPRINT.md",
        "API_VARIABLES.md",
    ]

    for doc_name in expected_docs:
        assert doc_name in content

    assert "评委阅读顺序" in content
    assert "建议提交包结构" in content
    assert "大工智能体平台" in content
    assert "平台智能体" in content
    assert "final_product_gate.py" in content
    assert "verify_final_artifacts.py" in content
    assert "validate_training_alignment.py" in content
    assert "audit_deployment_config.py" in content
    assert "prepare_platform_operator_pack.py" in content
