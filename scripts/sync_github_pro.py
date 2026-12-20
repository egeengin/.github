#!/usr/bin/env python3
"""
Idempotent GitHub Pro orchestrator for all repositories under an owner.

Usage:
  python3 scripts/sync_github_pro.py --audit
  python3 scripts/sync_github_pro.py --apply --archive-before 2023-06-01
"""

import argparse
import json
import subprocess
import sys
from typing import Any, Optional


def gh_api(method: str, endpoint: str, payload: Optional[dict[str, Any]] = None) -> tuple[int, Any]:
    cmd = ["gh", "api", "--method", method, endpoint]
    stdin_data = None
    if payload is not None:
        cmd.extend(["--input", "-"])
        stdin_data = json.dumps(payload)
    res = subprocess.run(cmd, input=stdin_data, capture_output=True, text=True)
    if res.returncode != 0:
        return res.returncode, res.stderr.strip() or res.stdout.strip()
    if not res.stdout.strip():
        return 0, None
    try:
        return 0, json.loads(res.stdout)
    except json.JSONDecodeError:
        return 0, res.stdout.strip()


def list_repos(owner: str) -> list[dict[str, Any]]:
    res = subprocess.run(
        [
            "gh", "repo", "list", owner, "--limit", "100",
            "--json", "name,visibility,isArchived,isFork,primaryLanguage,pushedAt,defaultBranchRef",
        ],
        capture_output=True, text=True, check=True,
    )
    return json.loads(res.stdout)


def ensure_ruleset(owner: str, repo: str, apply: bool) -> str:
    rc, rulesets = gh_api("GET", f"repos/{owner}/{repo}/rulesets")
    if rc != 0:
        return f"err({rc})"
    existing = [r for r in (rulesets or []) if r.get("name") == "protect-main"]
    if existing:
        return "ok(exists)"
    if not apply:
        return "missing"
    payload = {
        "name": "protect-main",
        "target": "branch",
        "enforcement": "active",
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [{"type": "deletion"}, {"type": "non_fast_forward"}],
    }
    rc, resp = gh_api("POST", f"repos/{owner}/{repo}/rulesets", payload)
    return "ok(created)" if rc == 0 else f"fail({resp[:60]})"


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit or apply GitHub Pro settings across repos.")
    parser.add_argument("--owner", default="egeengin")
    parser.add_argument("--apply", action="store_true", help="Apply changes (default is read-only audit)")
    parser.add_argument("--active-since", default="2025-01-01", help="ISO date for active repos")
    parser.add_argument("--archive-before", default="", help="Archive non-archived repos pushed before YYYY-MM-DD")
    args = parser.parse_args()

    repos = list_repos(args.owner)
    print(f"Found {len(repos)} repos for {args.owner} (mode={'APPLY' if args.apply else 'AUDIT'})\n")

    archived_count = 0
    for r in repos:
        name = r["name"]
        vis = r["visibility"]
        lang = (r.get("primaryLanguage") or {}).get("name") or "-"
        pushed = r["pushedAt"][:10]
        is_arch = r["isArchived"]

        if is_arch:
            archived_count += 1
            continue

        # Archive stale repos if requested
        if args.archive_before and pushed < args.archive_before:
            if args.apply:
                rc, err = gh_api("PATCH", f"repos/{args.owner}/{name}", {"archived": True})
                status = "archived" if rc == 0 else f"archive-err({err[:40]})"
                if rc == 0:
                    archived_count += 1
            else:
                status = "would-archive"
            print(f"[STALE]  {name:26s} {vis:7s} {pushed} -> {status}")
            continue

        # 1. Dependabot vulnerability alerts
        rc_da, _ = gh_api("GET", f"repos/{args.owner}/{name}/vulnerability-alerts")
        da_state = "on" if rc_da == 0 else "off"
        if rc_da != 0 and args.apply:
            rc_put, _ = gh_api("PUT", f"repos/{args.owner}/{name}/vulnerability-alerts")
            da_state = "enabled" if rc_put == 0 else "err"

        # 2. Dependabot automated security fixes (JS/TS/Python)
        dsf_state = "-"
        if lang in {"JavaScript", "TypeScript", "Python"}:
            if args.apply:
                rc_dsf, _ = gh_api("PUT", f"repos/{args.owner}/{name}/automated-security-fixes")
                dsf_state = "enabled" if rc_dsf == 0 else "err"
            else:
                dsf_state = "check"

        # 3. Secret scanning + push protection on public repos
        sec_state = "-"
        if vis == "PUBLIC":
            rc_r, rdata = gh_api("GET", f"repos/{args.owner}/{name}")
            sa = (rdata or {}).get("security_and_analysis") or {}
            ss = (sa.get("secret_scanning") or {}).get("status")
            pp = (sa.get("secret_scanning_push_protection") or {}).get("status")
            if ss == "enabled" and pp == "enabled":
                sec_state = "on"
            elif args.apply:
                rc_p, _ = gh_api(
                    "PATCH",
                    f"repos/{args.owner}/{name}",
                    {
                        "security_and_analysis": {
                            "secret_scanning": {"status": "enabled"},
                            "secret_scanning_push_protection": {"status": "enabled"},
                        }
                    },
                )
                sec_state = "enabled" if rc_p == 0 else "err"
            else:
                sec_state = f"ss={ss},pp={pp}"

        # 4. Ruleset on active repos
        rs_state = "-"
        if pushed >= args.active_since or name == ".github":
            rs_state = ensure_ruleset(args.owner, name, args.apply)

        print(
            f"[ACTIVE] {name:26s} {vis:7s} {lang:10s} {pushed} | "
            f"dep_alerts={da_state:7s} sec_fixes={dsf_state:7s} secret_scan={sec_state:12s} ruleset={rs_state}"
        )

    print(f"\nTotal archived repos: {archived_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
