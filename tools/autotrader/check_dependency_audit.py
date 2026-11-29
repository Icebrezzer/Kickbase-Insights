"""Fail CI on unexcepted high/critical dependency advisories."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CVE = re.compile(r"CVE-\d{4}-\d{4,}", re.IGNORECASE)
BLOCKING = {"high", "critical"}


def _read(path: str) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Audit-Bericht {path} fehlt oder ist ungültig: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Audit-Bericht {path} ist kein JSON-Objekt")
    return value


def _severity(value: object) -> str | None:
    if isinstance(value, str):
        normalized = value.strip().lower()
        return normalized if normalized in {"critical", "high", "moderate", "medium", "low", "unknown"} else None
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return _cvss_label(float(value))
    return None


def _cvss_label(score: float) -> str:
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    return "low"


def _cvss_v3_score(vector: str) -> float | None:
    """Score a CVSS v3.x base vector when an advisory omits its numeric score."""
    parts = dict(part.split(":", 1) for part in vector.split("/") if ":" in part)
    if parts.get("CVSS") != "3.1" and parts.get("CVSS") != "3.0":
        return None
    try:
        av = {"N": .85, "A": .62, "L": .55, "P": .2}[parts["AV"]]
        ac = {"L": .77, "H": .44}[parts["AC"]]
        scope = parts["S"]
        pr = ({"N": .85, "L": .62, "H": .27} if scope == "U" else {"N": .85, "L": .68, "H": .5})[parts["PR"]]
        ui = {"N": .85, "R": .62}[parts["UI"]]
        impacts = [{"N": 0, "L": .22, "H": .56}[parts[key]] for key in ("C", "I", "A")]
    except KeyError:
        return None
    impact_sub = 1 - math.prod(1 - value for value in impacts)
    if scope == "U":
        impact = 6.42 * impact_sub
    else:
        impact = 7.52 * (impact_sub - .029) - 3.25 * (impact_sub - .02) ** 15
    if impact <= 0:
        return 0.0
    exploitability = 8.22 * av * ac * pr * ui
    raw = min(impact + exploitability, 10.0) if scope == "U" else min(1.08 * (impact + exploitability), 10.0)
    return math.ceil(raw * 10) / 10


def _severity_from_osv(record: dict) -> str | None:
    explicit = _severity((record.get("database_specific") or {}).get("severity"))
    if explicit:
        return explicit
    for rating in record.get("severity") or []:
        if not isinstance(rating, dict):
            continue
        explicit = _severity(rating.get("severity"))
        if explicit:
            return explicit
        score = rating.get("score")
        if isinstance(score, str) and score.startswith("CVSS:3."):
            score = _cvss_v3_score(score)
        explicit = _severity(score)
        if explicit:
            return explicit
    return None


def _osv_record(vuln_id: str) -> dict:
    url = "https://api.osv.dev/v1/vulns/" + urllib.parse.quote(vuln_id, safe="")
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Kickbase-Insights-CI"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def _pip_findings(report: dict, osv_lookup=_osv_record) -> list[dict]:
    findings = []
    for dependency in report.get("dependencies", []):
        if not isinstance(dependency, dict):
            continue
        package = dependency.get("name", "unknown")
        for vuln in dependency.get("vulns", []):
            if not isinstance(vuln, dict):
                continue
            ids = [str(vuln.get("id", "")), *(str(v) for v in vuln.get("aliases", []))]
            severity = _severity(vuln.get("severity"))
            if severity is None:
                severity = _severity(vuln.get("cvss_score"))
            if severity is None:
                for vuln_id in ids:
                    if not vuln_id:
                        continue
                    try:
                        severity = _severity_from_osv(osv_lookup(vuln_id))
                    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError):
                        severity = None
                    if severity is not None:
                        break
            cves = sorted({match.upper() for value in ids for match in CVE.findall(value)})
            findings.append({"ecosystem": "pip", "package": package, "severity": severity or "unknown",
                             "cves": cves, "id": vuln.get("id", "unknown")})
    return findings


def _npm_findings(report: dict) -> list[dict]:
    findings = []
    vulnerabilities = report.get("vulnerabilities", {})
    if isinstance(vulnerabilities, dict):
        for package, item in vulnerabilities.items():
            if not isinstance(item, dict):
                continue
            advisories = [v for v in item.get("via", []) if isinstance(v, dict)]
            if not advisories:
                advisories = [item]
            for advisory in advisories:
                severity = _severity(advisory.get("severity")) or _severity(item.get("severity")) or "unknown"
                ids = [str(advisory.get(key, "")) for key in ("id", "source", "title", "url", "cve")]
                if isinstance(advisory.get("cves"), list):
                    ids.extend(str(value) for value in advisory["cves"])
                cves = sorted({match.upper() for value in ids for match in CVE.findall(value)})
                findings.append({"ecosystem": "npm", "package": package, "severity": severity,
                                 "cves": cves, "id": advisory.get("source") or advisory.get("title") or package})
    if report.get("error"):
        findings.append({"ecosystem": "npm", "package": "audit-service", "severity": "unknown", "cves": [],
                         "id": str(report["error"])})
    return findings


def _exceptions(data: dict, today: dt.date) -> tuple[dict, list[str]]:
    errors = []
    if data.get("schema_version") != 1 or not isinstance(data.get("entries"), list):
        return {}, ["Allowlist braucht schema_version 1 und eine entries-Liste"]
    allowed = {}
    for index, row in enumerate(data["entries"]):
        prefix = f"entries[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{prefix} muss ein Objekt sein")
            continue
        cve = str(row.get("cve", "")).upper()
        if not CVE.fullmatch(cve):
            errors.append(f"{prefix}.cve muss eine CVE-ID sein")
            continue
        for key in ("package", "ecosystem", "reason", "owner", "expires"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                errors.append(f"{prefix}.{key} fehlt")
        try:
            expiry = dt.date.fromisoformat(row.get("expires", ""))
        except (TypeError, ValueError):
            errors.append(f"{prefix}.expires muss YYYY-MM-DD sein")
        else:
            if expiry < today:
                errors.append(f"{prefix} {cve} ist am {expiry} abgelaufen")
        ecosystem = row.get("ecosystem")
        if ecosystem not in ("pip", "npm"):
            errors.append(f"{prefix}.ecosystem muss pip oder npm sein")
        if cve in allowed:
            errors.append(f"{prefix}.cve {cve} ist doppelt")
        allowed[cve] = row
    return allowed, errors


def evaluate(pip_report: dict, npm_report: dict, allowlist: dict, today: dt.date | None = None,
             osv_lookup=_osv_record) -> tuple[list[dict], list[str]]:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    exceptions, errors = _exceptions(allowlist, today)
    findings = _pip_findings(pip_report, osv_lookup) + _npm_findings(npm_report)
    blocking = []
    for finding in findings:
        if finding["severity"] not in BLOCKING | {"unknown"}:
            continue
        matches = [exceptions[cve] for cve in finding["cves"] if cve in exceptions]
        exception = next((row for row in matches if row.get("ecosystem") == finding["ecosystem"]
                         and row.get("package", "").lower() == finding["package"].lower()), None)
        if exception and finding["severity"] in BLOCKING:
            continue
        reason = "keine klassifizierte Schwere" if finding["severity"] == "unknown" else "keine gültige CVE-Ausnahme"
        blocking.append({**finding, "reason": reason})
    return blocking, errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pip", required=True, help="pip-audit JSON")
    parser.add_argument("--npm", required=True, help="npm audit JSON")
    parser.add_argument("--allowlist", required=True, help="versionierte CVE-Ausnahmen")
    args = parser.parse_args()
    try:
        pip_report, npm_report, allowlist = _read(args.pip), _read(args.npm), _read(args.allowlist)
        blocking, errors = evaluate(pip_report, npm_report, allowlist)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    for error in errors:
        print(f"Allowlist-Fehler: {error}", file=sys.stderr)
    for item in blocking:
        cve = ",".join(item["cves"]) or "ohne CVE"
        print(f"{item['ecosystem']} {item['package']} {item['severity']} {cve}: {item['reason']}", file=sys.stderr)
    if errors or blocking:
        return 1
    print("Keine nicht erlaubten High-/Critical-Schwachstellen gefunden.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
