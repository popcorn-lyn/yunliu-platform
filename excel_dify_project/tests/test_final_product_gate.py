import importlib.util
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "final_product_gate.py"


def load_gate_module():
    spec = importlib.util.spec_from_file_location("final_product_gate", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class FakeRunner:
    def __init__(
        self,
        readiness_output: Path,
        readiness_status: str = "ready",
        fail_check: bool = False,
        leak_outputs: bool = False,
        readiness_git_commit: str = "abc1234",
        release_git_commit: str = "abc1234",
        omit_release_path: bool = False,
        policy_sync_status: str = "ready",
        omit_policy_sync_report: bool = False,
        omit_platform_evidence_metadata: bool = False,
        corrupt_remote_smoke_sha: bool = False,
    ):
        self.readiness_output = readiness_output
        self.readiness_status = readiness_status
        self.fail_check = fail_check
        self.leak_outputs = leak_outputs
        self.readiness_git_commit = readiness_git_commit
        self.release_git_commit = release_git_commit
        self.omit_release_path = omit_release_path
        self.policy_sync_status = policy_sync_status
        self.omit_policy_sync_report = omit_policy_sync_report
        self.omit_platform_evidence_metadata = omit_platform_evidence_metadata
        self.corrupt_remote_smoke_sha = corrupt_remote_smoke_sha
        self.release_path = readiness_output.parent / "release.zip"
        self.commands: list[list[str]] = []

    def result(self, command, returncode: int, stdout: str, stderr: str = ""):
        if self.leak_outputs:
            stdout += "\nAuthorization: " + "Bearer " + "abcdefghijklmnopqrstuvwxyz123456"
            stdout += "\ncallback?" + "api_" + "tok" + "en=" + "realprodtoken123"
            stdout += "\nX-API-Token: " + "x-api-token-real-123456"
            stdout += "\nX-Zhifutong-Identity-Signature: sha256=" + "a" * 64
            stderr += "\nZHIFUTONG_" + "API_" + "TOKEN=" + "real-prod-token-1234567890"
            stderr += "\nZHIFUTONG_" + "IDENTITY_CONTEXT_" + "SECRET=real-identity-secret-1234567890"
            stderr += "\nsk-" + "A" * 40
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    def __call__(self, command, cwd, check, text, stdout, stderr):
        self.commands.append(list(command))
        command_text = " ".join(str(item) for item in command)
        if "check.sh" in command_text and self.fail_check:
            return self.result(command, 1, "quality failed")
        if "platform_readiness.py" in command_text:
            evidence_path = Path(command[command.index("--evidence") + 1])
            remote_smoke_path = Path(command[command.index("--remote-smoke") + 1])
            evidence_path.parent.mkdir(parents=True, exist_ok=True)
            remote_smoke_path.parent.mkdir(parents=True, exist_ok=True)
            evidence_path.write_text('{"evidence":"final"}\n', encoding="utf-8")
            remote_smoke_path.write_text('{"remote_smoke":"ready"}\n', encoding="utf-8")
            self.readiness_output.write_text(
                json.dumps(
                    {
                        "schema_version": "zhifutong.platform_readiness.v1",
                        "overall_status": self.readiness_status,
                        "git": {
                            "branch": "platform-agent-alignment",
                            "commit": self.readiness_git_commit,
                        },
                        "sections": [],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return self.result(command, 0, "Platform readiness: " + self.readiness_status)
        if "sync_policies.py" in command_text:
            if not self.omit_policy_sync_report:
                output_path = Path(command[command.index("--output") + 1])
                source_status = "template_only" if self.policy_sync_status == "template_only" else "ready"
                output_path.write_text(
                    json.dumps(
                        {
                            "schema_version": "zhifutong.policy_sync_plan.v1",
                            "overall_status": self.policy_sync_status,
                            "sources_file": str(command[command.index("--sources") + 1]),
                            "sources": [
                                {
                                    "name": "大连理工大学就业信息网政策文件",
                                    "status": source_status,
                                    "enabled": True,
                                }
                            ],
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            return self.result(command, 0, "Policy sync: " + self.policy_sync_status)
        if "build_release_package.py" in command_text:
            assert "--remote-smoke" in command
            evidence_path = Path(command[command.index("--evidence") + 1])
            remote_smoke_path = Path(command[command.index("--remote-smoke") + 1])
            evidence_sha = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
            remote_smoke_sha = hashlib.sha256(remote_smoke_path.read_bytes()).hexdigest()
            archived_remote_smoke_sha = "0" * 64 if self.corrupt_remote_smoke_sha else remote_smoke_sha
            remote_metadata_sha = "1" * 64 if self.corrupt_remote_smoke_sha else remote_smoke_sha
            evidence_files = [] if self.omit_platform_evidence_metadata else [
                "evidence.json",
                "reports/remote_smoke.json",
            ]
            evidence_file_hashes = [] if self.omit_platform_evidence_metadata else [
                {"path": "evidence.json", "sha256": evidence_sha},
                {"path": "reports/remote_smoke.json", "sha256": archived_remote_smoke_sha},
            ]
            with zipfile.ZipFile(self.release_path, "w") as archive:
                archive.writestr(
                    "zhifutong-platform-agent/RELEASE_CONTENTS.json",
                    json.dumps(
                        {
                            "schema_version": "zhifutong.release_contents.v1",
                            "package_name": "zhifutong-platform-agent",
                            "version": "2026.06",
                            "git_commit": self.release_git_commit,
                            "generated_at": "2026-06-21T00:00:00+00:00",
                            "file_count": 131,
                            "files": [{"path": "README.md", "sha256": "a" * 64}],
                            "platform_evidence_included": not self.omit_platform_evidence_metadata,
                            "platform_evidence_files": evidence_files,
                            "platform_evidence_file_hashes": evidence_file_hashes,
                            "remote_smoke_included": not self.omit_platform_evidence_metadata,
                            "remote_smoke_file": "" if self.omit_platform_evidence_metadata else "remote_smoke.json",
                            "remote_smoke_sha256": "" if self.omit_platform_evidence_metadata else remote_metadata_sha,
                        },
                        ensure_ascii=False,
                    ),
                )
            stdout_text = "Included files: 131\n"
            if not self.omit_release_path:
                stdout_text = f"Release package written: {self.release_path}\n" + stdout_text
            return self.result(command, 0, stdout_text)
        if "verify_release_package.py" in command_text:
            assert str(self.release_path) in command
            assert "--manifest" in command
            return self.result(command, 0, f"Release package verification passed: {self.release_path}")
        if "verify_final_artifacts.py" in command_text:
            assert str(self.release_path) in command
            return self.result(command, 0, "Final artifact verification passed: 4 artifact(s) scanned.")
        return self.result(command, 0, "ok")


def test_final_product_gate_builds_release_only_when_ready(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    gate_output = tmp_path / "gate.json"
    runner = FakeRunner(readiness_output)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=gate_output,
        runner=runner,
    )

    assert report["overall_status"] == "ready"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "release_package",
        "release_evidence_attachment",
        "release_integrity",
        "release_commit_alignment",
        "artifact_verification",
        "gate_report_verification",
    ]
    assert report["steps"][-1]["status"] == "pass"
    assert report["release_package"] == str(runner.release_path)
    expected_sha = hashlib.sha256(runner.release_path.read_bytes()).hexdigest()
    expected_remote_sha = hashlib.sha256((tmp_path / "remote.json").read_bytes()).hexdigest()
    expected_metadata = {
        "schema_version": "zhifutong.release_contents.v1",
        "package_name": "zhifutong-platform-agent",
        "version": "2026.06",
        "git_commit": "abc1234",
        "generated_at": "2026-06-21T00:00:00+00:00",
        "file_count": 131,
        "file_hash_count": 1,
        "platform_evidence_included": True,
        "platform_evidence_file_count": 2,
        "remote_smoke_included": True,
        "remote_smoke_file": "remote_smoke.json",
        "remote_smoke_sha256": expected_remote_sha,
    }
    assert report["release_package_sha256"] == expected_sha
    assert report["release_metadata"] == expected_metadata
    assert report["steps"][2]["details"]["overall_status"] == "ready"
    assert report["steps"][2]["details"]["source_count"] == 1
    assert report["steps"][3]["details"] == {
        "release_package": str(runner.release_path),
        "release_package_sha256": expected_sha,
        "release_metadata": expected_metadata,
    }
    assert report["steps"][4]["status"] == "pass"
    assert report["steps"][4]["details"]["remote_smoke_sha256_match"] is True
    assert gate_output.is_file()
    assert "--require-remote-smoke" in " ".join(runner.commands[1])


def test_final_product_gate_does_not_package_when_readiness_is_pending(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, readiness_status="repo_ready_platform_pending")

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "gate_report_verification",
    ]
    assert report["steps"][1]["status"] == "fail"
    assert report["steps"][-1]["status"] == "pass"
    assert not any("build_release_package.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_does_not_package_when_policy_sources_are_template_only(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, policy_sync_status="template_only")

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "gate_report_verification",
    ]
    assert report["steps"][2]["status"] == "fail"
    assert "policy sources must be real" in report["steps"][2]["stderr_tail"]
    assert not any("build_release_package.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_fails_when_policy_sync_report_is_missing(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, omit_policy_sync_report=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "gate_report_verification",
    ]
    assert report["steps"][2]["status"] == "fail"
    assert "policy sync report error" in report["steps"][2]["stderr_tail"]
    assert not any("build_release_package.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_stops_when_quality_gate_fails(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, fail_check=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "gate_report_verification",
    ]
    assert report["steps"][-1]["status"] == "pass"


def test_final_product_gate_rejects_release_from_different_commit(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, release_git_commit="def5678")

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "release_package",
        "release_evidence_attachment",
        "release_integrity",
        "release_commit_alignment",
        "gate_report_verification",
    ]
    alignment = report["steps"][6]
    assert alignment["status"] == "fail"
    assert alignment["details"] == {
        "expected_git_commit": "abc1234",
        "release_git_commit": "def5678",
    }
    assert not any("verify_final_artifacts.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_fails_when_release_path_is_not_reported(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, omit_release_path=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert report["release_package"] == ""
    assert report["release_package_sha256"] == ""
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "release_package",
        "gate_report_verification",
    ]
    assert report["steps"][3]["status"] == "fail"
    assert "release package path was not reported" in report["steps"][3]["stderr_tail"]
    assert not any("verify_release_package.py" in " ".join(command) for command in runner.commands)
    assert not any("verify_final_artifacts.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_rejects_release_without_platform_evidence_metadata(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, omit_platform_evidence_metadata=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    assert [step["id"] for step in report["steps"]] == [
        "quality_gate",
        "final_readiness",
        "policy_sources",
        "release_package",
        "release_evidence_attachment",
        "gate_report_verification",
    ]
    attachment = report["steps"][4]
    assert attachment["status"] == "fail"
    assert "platform_evidence_included must be true" in attachment["stderr_tail"]
    assert "platform_evidence_files must include evidence.json" in attachment["stderr_tail"]
    assert not any("verify_release_package.py" in " ".join(command) for command in runner.commands)
    assert not any("verify_final_artifacts.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_rejects_release_with_mismatched_remote_smoke_sha(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    runner = FakeRunner(readiness_output, corrupt_remote_smoke_sha=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=None,
        runner=runner,
    )

    assert report["overall_status"] == "failed"
    attachment = report["steps"][4]
    assert attachment["id"] == "release_evidence_attachment"
    assert attachment["status"] == "fail"
    assert "reports/remote_smoke.json sha256 must match the remote smoke argument" in attachment["stderr_tail"]
    assert "remote_smoke_sha256 must match the remote smoke argument" in attachment["stderr_tail"]
    assert not any("verify_release_package.py" in " ".join(command) for command in runner.commands)


def test_final_product_gate_redacts_step_output_before_writing_report(tmp_path):
    gate = load_gate_module()
    readiness_output = tmp_path / "readiness.json"
    gate_output = tmp_path / "gate.json"
    runner = FakeRunner(readiness_output, leak_outputs=True)

    report = gate.run_final_product_gate(
        evidence=tmp_path / "evidence.json",
        remote_smoke=tmp_path / "remote.json",
        readiness_output=readiness_output,
        gate_output=gate_output,
        runner=runner,
    )

    rendered_report = json.dumps(report, ensure_ascii=False)
    rendered_file = gate_output.read_text(encoding="utf-8")
    for rendered in (rendered_report, rendered_file):
        assert "abcdefghijklmnopqrstuvwxyz123456" not in rendered
        assert "realprodtoken123" not in rendered
        assert "x-api-token-real-123456" not in rendered
        assert "real-prod-token-1234567890" not in rendered
        assert "real-identity-secret-1234567890" not in rendered
        assert "sha256=" + "a" * 64 not in rendered
        assert "sk-" + "A" * 40 not in rendered
        assert "<token>" in rendered
        assert "<signature>" in rendered


def test_final_product_gate_self_scan_scrubs_unredacted_report_fields():
    gate = load_gate_module()
    token_query = "api_" + "tok" + "en=" + "unredacted-value-123456"
    report = {
        "schema_version": "zhifutong.final_product_gate.v1",
        "generated_at": "2026-06-21T00:00:00+00:00",
        "overall_status": "ready",
        "inputs": {},
        "readiness_overall_status": "ready",
        "release_package": "/tmp/release.zip",
        "steps": [
            {
                "id": "unexpected",
                "label": "unexpected",
                "status": "pass",
                "command": "curl https://example.edu?" + token_query,
                "returncode": 0,
                "stdout_tail": "ok",
                "stderr_tail": "",
            }
        ],
    }

    finalized = gate.finalize_report_for_output(report, {"overall_status": "ready"})
    rendered = json.dumps(finalized, ensure_ascii=False)

    assert finalized["overall_status"] == "failed"
    assert finalized["steps"][-1]["id"] == "gate_report_verification"
    assert finalized["steps"][-1]["status"] == "fail"
    assert "unredacted-value-123456" not in rendered
    assert "[REDACTED_BY_GATE_REPORT_VERIFICATION]" in rendered
