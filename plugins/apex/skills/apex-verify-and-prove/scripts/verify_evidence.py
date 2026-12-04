#!/usr/bin/env python3
"""
Apex Runtime Evidence, Tiered Gate & Anti-Vacuous-Pass Verifier (`verify_evidence.py`)
======================================================================================

Executes one or more verification commands and produces concrete proof:
- Captures exact command, exit code, wall-clock duration, and output tail
- Handles command timeouts gracefully without crashing `--json` callers
- Flags vacuous green runs (`EVD-001` CRITICAL) when test runners exit 0 with
  `collected 0 items`, `0 passed`, `ran 0 tests`, `running 0 tests` (cargo),
  `[no test files]` (Go), `0 passing` (Mocha), or `Total tests: 0` (.NET)!
- Enforces safe tiered gates (`--tier {full,affected}` + `--ship`): blocks
  shipping on affected-only runs (`EVD-002` CRITICAL) unless an automated
  `push` / `pull_request` / `merge_group` CI workflow running a non-smoke test
  suite actually exists in the repository!

Run `python verify_evidence.py --self-test` to verify offline.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Set

VACUOUS_TEST_PATTERNS = [
    re.compile(r"\bcollected\s+0\s+items\b", re.IGNORECASE),
    re.compile(r"\bran\s+0\s+tests\b", re.IGNORECASE),
    re.compile(r"\brunning\s+0\s+tests\b", re.IGNORECASE),
    re.compile(r"\bno\s+tests?\s+(?:found|ran|collected|is\s+available)\b", re.IGNORECASE),
    re.compile(r"\btotal\s+tests\s*:\s*0\b", re.IGNORECASE),
    re.compile(r"\[no\s+test\s+files\]", re.IGNORECASE),
]
REAL_PASS_COUNT_RE = re.compile(r"\b[1-9]\d*\s+(?:passed|passing)\b", re.IGNORECASE)
ZERO_PASS_COUNT_RE = re.compile(r"\b0\s+(?:passed|passing)\b", re.IGNORECASE)

CI_TEST_RUNNER_RE = re.compile(
    r"\b(?:pytest|py\.test|python\S*\s+-m\s+unittest|vitest|jest|mocha|playwright\s+test|cargo\s+(?:test|nextest)|go\s+test|dotnet\s+test|(?:npm|pnpm|yarn|bun)\s+(?:run\s+)?test(?::\S+)?|mvn\s+test|(?:\./)?gradlew?\s+(?:test|check)|(?:bundle\s+exec\s+)?rspec|bazel\s+test|ctest|tox|nox)\b",
    re.IGNORECASE,
)
CI_INSTALL_OR_ECHO_RE = re.compile(
    r"^\s*(?:sudo\s+)?(?:echo\b|python\S*\s+-m\s+pip\s+install\b|pip3?\s+install\b|uv\s+(?:pip\s+)?(?:install|add|sync)\b|pipx\s+install\b|poetry\s+(?:install|add)\b|pdm\s+(?:install|add)\b|conda\s+install\b|(?:npm|pnpm|yarn|bun)\s+(?:install|i|add|ci)\b)",
    re.IGNORECASE,
)
CI_SMOKE_OR_SUBSET_RE = re.compile(
    r"""(?ix)
    \btest:(?:smoke|sanity|quick|fast|health)\b
    |(?:^|\s)(?:-m|--mark|-t|--tag|--tags|--grep|--testNamePattern|--selectProjects|--project)\s+["']?(?:smoke|sanity|quick|fast|health)\b
    |(?:^|\s)-k\s+\S+
    |\bsmoke\b
    |(?:^|\s)[\w./\\-]+(?:\.test\.[jt]sx?|\.spec\.[jt]sx?|_test\.py|_test\.go)(?:\s|$)
    |(?:^|\s)(?:[\w./\\-]+/)?test_[\w]+\.py(?:\s|$)
    """
)
AUTOMATED_GH_TRIGGERS = {"push", "pull_request", "pull_request_target", "merge_group"}
DISABLED_IF_RE = re.compile(
    r"""(?ix)
    ^\s*(?:\$\{\{\s*)?(?:
        false
        |['"]false['"]
        |0\s*==\s*1
        |(?:always|success|failure)\s*\(\s*\)\s*&&\s*false
        |false\s*&&\s*.+
    )(?:\s*\}\})?\s*$
    """
)
YAML_RUN_KEY_RE = re.compile(r"^(\s*)(?:-\s*)?(run|script)\s*:\s*(.*)$")


def _strip_yaml_comment(raw: str) -> str:
    return re.sub(r"(?:^|\s)#.*$", "", raw).rstrip()


def _gh_workflow_has_automated_trigger(content: str) -> bool:
    in_on_block = False
    on_indent = 0
    found_triggers: Set[str] = set()

    for raw in content.splitlines():
        clean = _strip_yaml_comment(raw)
        if not clean.strip():
            continue
        indent = len(clean) - len(clean.lstrip(" "))
        stripped = clean.strip()

        if in_on_block:
            if indent <= on_indent:
                in_on_block = False
            else:
                key_m = re.match(r"^['\"]?([A-Za-z_][\w-]*)['\"]?\s*(?::|$)", stripped)
                if key_m:
                    found_triggers.add(key_m.group(1).lower())
                continue

        on_m = re.match(r"^(\s*)(?:on|'on'|\"on\")\s*:\s*(.*)$", clean)
        if on_m and len(on_m.group(1)) == 0:
            rest = on_m.group(2).strip()
            if not rest:
                in_on_block = True
                on_indent = 0
            elif rest.startswith("[") and rest.endswith("]"):
                for item in rest[1:-1].split(","):
                    tok = item.strip().strip("'\"")
                    if tok:
                        found_triggers.add(tok.lower())
            else:
                found_triggers.add(rest.strip("'\"").lower())

    return bool(found_triggers & AUTOMATED_GH_TRIGGERS)


def _consume_run_directive(stripped: str, indent: int, step_cmds: List[str]) -> Optional[int]:
    run_m = re.match(r"^run\s*:\s*(.*)$", stripped)
    if not run_m:
        return None
    rest = run_m.group(1).strip()
    if rest in {"|", "|-", "|+", ">", ">-", ">+", ""}:
        return indent
    step_cmds.append(rest.strip("'\""))
    return None


def _extract_gh_actions_active_commands(content: str) -> List[str]:
    if not _gh_workflow_has_automated_trigger(content):
        return []

    active_cmds: List[str] = []
    in_jobs = False
    job_indent: Optional[int] = None
    job_disabled = False
    in_steps = False
    steps_indent = 0
    step_item_indent: Optional[int] = None
    step_disabled = False
    step_cmds: List[str] = []
    run_block_indent: Optional[int] = None

    def flush_step() -> None:
        nonlocal step_cmds, step_disabled
        if step_cmds and not job_disabled and not step_disabled:
            active_cmds.extend(step_cmds)
        step_cmds = []
        step_disabled = False

    for raw in content.splitlines():
        clean = _strip_yaml_comment(raw)
        if not clean.strip():
            continue
        indent = len(clean) - len(clean.lstrip(" "))
        stripped = clean.strip()

        if run_block_indent is not None:
            if indent > run_block_indent:
                step_cmds.append(stripped)
                continue
            run_block_indent = None

        if indent == 0:
            flush_step()
            in_jobs = bool(re.match(r"^jobs\s*:\s*$", stripped))
            job_indent = None
            in_steps = False
            continue
        if not in_jobs:
            continue
        if job_indent is None and not stripped.startswith("-"):
            job_indent = indent
        if job_indent is not None and indent == job_indent and re.match(r"^[A-Za-z0-9_-]+\s*:\s*$", stripped):
            flush_step()
            job_disabled = False
            in_steps = False
            step_item_indent = None
            continue

        if not in_steps:
            if_m = re.match(r"^if\s*:\s*(.+)$", stripped)
            if if_m and DISABLED_IF_RE.match(if_m.group(1)):
                job_disabled = True
            elif re.match(r"^steps\s*:\s*$", stripped):
                in_steps = True
                steps_indent = indent
                step_item_indent = None
            continue

        if indent <= steps_indent and not stripped.startswith("-"):
            flush_step()
            in_steps = False
            continue

        if stripped.startswith("-") and (step_item_indent is None or indent == step_item_indent):
            flush_step()
            step_item_indent = indent
            after_dash = stripped[1:].strip()
            if_inline = re.match(r"^if\s*:\s*(.+)$", after_dash)
            if if_inline and DISABLED_IF_RE.match(if_inline.group(1)):
                step_disabled = True
            run_block_indent = _consume_run_directive(after_dash, indent, step_cmds)
            continue

        if_step = re.match(r"^if\s*:\s*(.+)$", stripped)
        if if_step and DISABLED_IF_RE.match(if_step.group(1)):
            step_disabled = True
        else:
            maybe_blk = _consume_run_directive(stripped, indent, step_cmds)
            if maybe_blk is not None:
                run_block_indent = maybe_blk

    flush_step()
    return active_cmds


def _extract_ci_command_lines(cfg: Path, content: str) -> List[str]:
    norm = cfg.as_posix().lower()
    if "/.github/workflows/" in f"/{norm}":
        return _extract_gh_actions_active_commands(content)

    suffix = cfg.suffix.lower()
    if suffix not in {".yml", ".yaml"}:
        out: List[str] = []
        for raw in content.splitlines():
            clean = re.sub(r"(?:^|\s)(?:#|//).*$", "", raw).strip()
            if clean:
                out.append(clean)
        return out

    # Generic YAML CI (.gitlab-ci.yml, azure-pipelines.yml, .circleci/config.yml, buildkite)
    if re.search(r"(?m)^\s*trigger\s*:\s*none\s*$", content) and re.search(r"(?m)^\s*pr\s*:\s*none\s*$", content):
        return []

    cmd_lines: List[str] = []
    block_indent: Optional[int] = None
    block_is_script_list = False
    job_disabled = False

    for raw in content.splitlines():
        clean = _strip_yaml_comment(raw)
        if not clean.strip():
            continue
        indent = len(clean) - len(clean.lstrip(" "))
        stripped = clean.strip()

        if indent == 0 and re.match(r"^[A-Za-z0-9_.-]+\s*:\s*$", stripped):
            job_disabled = False

        if re.match(r"^when\s*:\s*(?:manual|never)\s*$", stripped) or re.match(r"^condition\s*:\s*false\s*$", stripped, re.IGNORECASE):
            job_disabled = True

        if block_indent is not None:
            if block_is_script_list and indent >= block_indent and stripped.startswith("- "):
                if not job_disabled:
                    cmd_lines.append(stripped[2:].strip())
                continue
            if not block_is_script_list and indent > block_indent:
                if not job_disabled:
                    cmd_lines.append(stripped)
                continue
            block_indent = None
            block_is_script_list = False

        m = YAML_RUN_KEY_RE.match(clean)
        if not m or job_disabled:
            continue
        key_indent = len(m.group(1))
        key_name = m.group(2)
        rest = m.group(3).strip()
        if rest in {"|", "|-", "|+", ">", ">-", ">+"}:
            block_indent = key_indent
            block_is_script_list = False
        elif rest == "":
            block_indent = key_indent
            block_is_script_list = key_name == "script"
        else:
            cmd_lines.append(rest.strip("'\""))
    return cmd_lines


def _line_invokes_full_test_runner(cmd_line: str) -> bool:
    for subcmd in re.split(r"&&|\|\||;|\|", cmd_line):
        seg = subcmd.strip()
        if not seg or CI_INSTALL_OR_ECHO_RE.match(seg):
            continue
        if CI_TEST_RUNNER_RE.search(seg) and not CI_SMOKE_OR_SUBSET_RE.search(seg):
            return True
    return False


@dataclass
class CommandProof:
    command: str
    exit_code: int
    duration_ms: int
    vacuous_warning: Optional[str]
    passed: bool
    output_excerpt: str


def detect_ci_full_suite_gate(workspace: Path) -> Optional[str]:
    """Return the relative path of an active, automated CI config running non-smoke tests if present, else None."""
    root = workspace.resolve()
    try:
        top = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if top.returncode == 0 and top.stdout.strip():
            root = Path(top.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        root = workspace.resolve()

    candidates: List[Path] = []
    gh_workflows = root / ".github" / "workflows"
    if gh_workflows.is_dir():
        candidates.extend(sorted(gh_workflows.glob("*.yml")) + sorted(gh_workflows.glob("*.yaml")))
    for rel in (".gitlab-ci.yml", "azure-pipelines.yml", ".circleci/config.yml", "Jenkinsfile", "buildkite.yml", ".buildkite/pipeline.yml"):
        p = root / rel
        if p.is_file():
            candidates.append(p)

    for cfg in candidates:
        try:
            content = cfg.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        cmd_lines = _extract_ci_command_lines(cfg, content)
        if any(_line_invokes_full_test_runner(line) for line in cmd_lines):
            try:
                return cfg.relative_to(root).as_posix()
            except ValueError:
                return cfg.name
    return None


def inspect_output_for_vacuous_pass(exit_code: int, combined_output: str) -> Optional[str]:
    if exit_code != 0:
        return None
    has_real_passes = bool(REAL_PASS_COUNT_RE.search(combined_output))
    if not has_real_passes:
        m_zero = ZERO_PASS_COUNT_RE.search(combined_output)
        if m_zero:
            return f"EVD-001: Command exited 0 but matched vacuous test pattern `{m_zero.group(0)}` (zero real tests executed!)."
        for pat in VACUOUS_TEST_PATTERNS:
            m = pat.search(combined_output)
            if m:
                return f"EVD-001: Command exited 0 but matched vacuous test pattern `{m.group(0)}` (zero real tests executed!)."
    return None


def run_proof_command(command: str, timeout_sec: int = 120) -> CommandProof:
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        partial = ((exc.stdout or "") + "\n" + (exc.stderr or "")).strip()
        return CommandProof(
            command=command,
            exit_code=124,
            duration_ms=elapsed_ms,
            vacuous_warning=f"EVD-TIMEOUT: Command timed out after {timeout_sec}s.",
            passed=False,
            output_excerpt="\n".join(partial.splitlines()[-25:]),
        )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
    vacuous = inspect_output_for_vacuous_pass(proc.returncode, combined)
    passed = proc.returncode == 0 and vacuous is None
    tail = "\n".join(combined.splitlines()[-25:])
    return CommandProof(
        command=command,
        exit_code=proc.returncode,
        duration_ms=elapsed_ms,
        vacuous_warning=vacuous,
        passed=passed,
        output_excerpt=tail,
    )


def evaluate_tier_gate(tier: str, ship: bool, workspace: Path) -> tuple[bool, Optional[str], Optional[str]]:
    """Return (tier_ok, ci_workflow_path, gate_warning_or_error)."""
    ci_wf = detect_ci_full_suite_gate(workspace)
    if tier != "affected":
        return True, ci_wf, None
    if ci_wf is not None:
        return True, ci_wf, None
    if ship:
        return (
            False,
            None,
            "EVD-002: `--tier affected` blocked on `--ship` because no active automated CI full-suite workflow (on push/pull_request/merge_group) was found in this repo. Run the full test suite (`--tier full`) before shipping.",
        )
    return (
        True,
        None,
        "Note: No automated CI full-suite workflow detected in workspace; remember to run the full test suite (`--tier full`) before `/apex:ship`.",
    )


def _run_self_test() -> int:
    assert inspect_output_for_vacuous_pass(0, "=== collected 0 items ===") is not None
    assert inspect_output_for_vacuous_pass(0, "Ran 0 tests in 0.000s\nOK") is not None
    assert inspect_output_for_vacuous_pass(0, "?   acme/pkg [no test files]") is not None
    assert inspect_output_for_vacuous_pass(0, "running 0 tests\ntest result: ok.") is not None
    assert inspect_output_for_vacuous_pass(0, "0 passed, 1 skipped\n42 passed in 0.5s") is None
    assert inspect_output_for_vacuous_pass(0, "=== 14 passed in 0.42s ===") is None
    assert inspect_output_for_vacuous_pass(1, "=== 1 failed, 0 passed ===") is None

    ok_proof = run_proof_command(f'"{sys.executable}" -c "print(\'42 assertions verified\')"')
    assert ok_proof.passed is True and ok_proof.exit_code == 0

    vac_proof = run_proof_command(f'"{sys.executable}" -c "print(\'collected 0 items\')"')
    assert vac_proof.passed is False and vac_proof.vacuous_warning is not None

    with tempfile.TemporaryDirectory() as tmp:
        ws = Path(tmp)
        subprocess.run(["git", "init", "-q", str(ws)], check=False)
        ok_no_ci, wf_none, err_ship = evaluate_tier_gate("affected", ship=True, workspace=ws)
        assert ok_no_ci is False and wf_none is None and err_ship and "EVD-002" in err_ship

        wf_dir = ws / ".github" / "workflows"
        wf_dir.mkdir(parents=True)
        # Manual-only, if: false, and smoke-only workflows must all fail EVD-002
        (wf_dir / "manual.yml").write_text("on: workflow_dispatch\njobs:\n  test:\n    steps:\n      - run: pytest\n", encoding="utf-8")
        (wf_dir / "disabled.yml").write_text("on: [push]\njobs:\n  test:\n    if: false\n    steps:\n      - run: pytest\n", encoding="utf-8")
        (wf_dir / "smoke.yml").write_text("on:\n  pull_request:\njobs:\n  smoke:\n    steps:\n      - run: pytest -m smoke\n", encoding="utf-8")
        ok_weak, wf_weak, _ = evaluate_tier_gate("affected", ship=True, workspace=ws)
        assert ok_weak is False and wf_weak is None

        # Active push/pull_request workflow running full suite passes
        (wf_dir / "ci.yml").write_text("on: [push, pull_request]\njobs:\n  test:\n    steps:\n      - run: pytest -q\n", encoding="utf-8")
        ok_with_ci, wf_found, err_none = evaluate_tier_gate("affected", ship=True, workspace=ws)
        assert ok_with_ci is True and wf_found == ".github/workflows/ci.yml" and err_none is None

    print("PASS  verify_evidence.py self-test (runtime proof, EVD-001 vacuous pass & EVD-002 active automated CI-gate checks succeeded)")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute verification commands and emit concrete runtime proof")
    parser.add_argument("--cmd", action="append", default=[], help="Verification command to execute (repeatable)")
    parser.add_argument(
        "--tier",
        choices=("full", "affected"),
        default="full",
        help="Suite tier: 'full' (default) or 'affected' (requires verified CI full-suite gate when combined with --ship)",
    )
    parser.add_argument(
        "--ship",
        action="store_true",
        help="Enforce branch-finish / PR-ship safety: rejects `--tier affected` when no active automated CI full-suite workflow exists",
    )
    parser.add_argument("--workspace", default=".", help="Workspace path used to inspect CI test workflows")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        sys.exit(_run_self_test())

    if not args.cmd:
        parser.error("Provide at least one `--cmd \"...\"` or `--self-test`.")

    tier_ok, ci_wf, tier_msg = evaluate_tier_gate(args.tier, args.ship, Path(args.workspace))
    proofs: List[CommandProof] = [run_proof_command(c, timeout_sec=args.timeout) for c in args.cmd]
    all_passed = tier_ok and all(p.passed for p in proofs)

    if args.json:
        print(
            json.dumps(
                {
                    "passed": all_passed,
                    "tier": args.tier,
                    "ship": args.ship,
                    "ci_full_suite_workflow": ci_wf,
                    "tier_gate_message": tier_msg,
                    "proofs": [asdict(p) for p in proofs],
                },
                indent=2,
            )
        )
    else:
        print(f"### Verification Proof (tier=`{args.tier}`{', ship-gate' if args.ship else ''})")
        if ci_wf and args.tier == "affected":
            print(f"- **CI Full-Suite Gate Verified**: `{ci_wf}`")
        if tier_msg:
            print(f"- **{tier_msg}**")
        for p in proofs:
            status = "PASS" if p.passed else "FAIL"
            print(f"- **[{status}]** `{p.command}` -> `exit {p.exit_code}` ({p.duration_ms}ms)")
            if p.vacuous_warning:
                print(f"  - **{p.vacuous_warning}**")
            if p.output_excerpt:
                indented = "\n".join(f"    {ln}" for ln in p.output_excerpt.splitlines()[-8:])
                print(f"  - Output tail:\n```text\n{indented}\n```")
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
