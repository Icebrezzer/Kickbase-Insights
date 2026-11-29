"""Policy tests for dependency audit reports."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_dependency_audit as audit  # noqa: E402


def main() -> None:
    today = dt.date(2026, 11, 29)
    pip_report = {"dependencies": [{"name": "demo-pkg", "version": "1", "vulns": [
        {"id": "PYSEC-2026-1", "aliases": ["CVE-2026-1234"], "severity": "high"}
    ]}]}
    empty = {"dependencies": []}
    no_npm = {"vulnerabilities": {}}
    blocked, errors = audit.evaluate(pip_report, no_npm, {"schema_version": 1, "entries": []}, today)
    assert not errors and len(blocked) == 1 and blocked[0]["severity"] == "high", (blocked, errors)

    exception = {"schema_version": 1, "entries": [{
        "cve": "CVE-2026-1234", "package": "demo-pkg", "ecosystem": "pip",
        "reason": "Upstream fix is not yet available; usage path is not reachable.",
        "owner": "security@example.org", "expires": "2026-12-31",
    }]}
    blocked, errors = audit.evaluate(pip_report, no_npm, exception, today)
    assert not errors and not blocked, (blocked, errors)

    expired = {"schema_version": 1, "entries": [{**exception["entries"][0], "expires": "2026-11-28"}]}
    blocked, errors = audit.evaluate(pip_report, no_npm, expired, today)
    assert errors and not blocked, (blocked, errors)

    medium = {"dependencies": [{"name": "demo-pkg", "version": "1", "vulns": [
        {"id": "PYSEC-2026-2", "aliases": ["CVE-2026-5678"], "severity": "medium"}
    ]}]}
    blocked, errors = audit.evaluate(medium, no_npm, {"schema_version": 1, "entries": []}, today)
    assert not errors and not blocked, (blocked, errors)

    osv = {"severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}]}
    assert audit._severity_from_osv(osv) == "critical"
    blocked, errors = audit.evaluate(empty, no_npm, {"schema_version": 1, "entries": []}, today)
    assert not errors and not blocked
    print("All dependency audit policy checks passed.")


if __name__ == "__main__":
    main()
