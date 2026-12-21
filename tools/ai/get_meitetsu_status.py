from __future__ import annotations

from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

import requests
from bs4 import BeautifulSoup, Tag

try:
    from railway_debug_dump import save_railway_debug_dump
except ModuleNotFoundError:
    from tools.ai.railway_debug_dump import save_railway_debug_dump


URL = "https://top.meitetsu.co.jp/em/"
KNOWN_EM_LEVELS = {"emLv01", "emLv02"}
SUSPENSION_STATUS_MARKERS = ("運転見合せ", "運転見合わせ")
ABNORMAL_STATUS_MARKERS = (
    *SUSPENSION_STATUS_MARKERS,
    "遅延",
    "一部運休",
    "運休",
    "振替輸送",
)
NORMAL_STATUS_MARKERS = (
    "平常運転",
    "平常通り",
    "通常運転",
    "遅れはございません",
    "運行に関する情報はありません",
)
SERVICE_INFO_MARKERS = (
    "サービス時間",
    "ご利用時間",
    "情報提供時間",
)
DETAIL_LABELS = ("区間", "路線", "理由", "備考")
REMARK_IGNORE_PATTERNS = (
    "列車走行位置",
    "特別車両券の払いもどし",
    "特別車両券の取扱い",
    "お知らせした時刻よりも列車の到着が遅くなることがあります",
)
IMPORTANT_REMARK_MARKERS = (
    "踏切通行不可",
    "踏切が通行できません",
    "点検中",
    "点検作業",
    "再開準備",
    "運転再開の準備",
    "振替輸送",
)


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _cell_values(cell: Tag | None) -> list[str]:
    if cell is None:
        return []

    structured_items = [
        _clean_text(item.get_text(" ", strip=True))
        for item in cell.select("dt, dd, li")
    ]
    values = [item for item in structured_items if item]
    if values:
        return list(dict.fromkeys(values))

    text = _clean_text(cell.get_text(" ", strip=True))
    return [text] if text else []


def _detail_rows(block: Tag) -> dict[str, list[str]]:
    details: dict[str, list[str]] = {}
    for row in block.select("tr"):
        header = row.find("th")
        cell = row.find("td")
        label = _clean_text(header.get_text(" ", strip=True) if header else "")
        if label not in DETAIL_LABELS:
            continue
        values = _cell_values(cell)
        if label == "備考":
            values = [
                value
                for value in values
                if not any(pattern in value for pattern in REMARK_IGNORE_PATTERNS)
            ]
        if values:
            details[label] = values
    return details


def _important_remarks(block: Tag) -> list[str]:
    remarks: list[str] = []
    for text_node in block.find_all(string=True):
        text = _clean_text(text_node)
        if not text or not any(marker in text for marker in IMPORTANT_REMARK_MARKERS):
            continue
        parent = text_node.parent
        container = (
            parent
            if parent and parent.name in ("li", "dd", "p", "td")
            else parent.find_parent(["li", "dd", "p", "td"])
            if parent
            else None
        )
        candidate = _clean_text((container or parent).get_text(" ", strip=True) if (container or parent) else text)
        if candidate and not any(pattern in candidate for pattern in REMARK_IGNORE_PATTERNS):
            remarks.append(candidate)
    return list(dict.fromkeys(remarks))


def _merge_important_remarks(block: Tag, details: dict[str, list[str]]) -> None:
    existing = details.setdefault("備考", [])
    for remark in _important_remarks(block):
        if any(remark == value or remark in value for value in existing):
            continue
        existing.append(remark)
    if not existing:
        details.pop("備考", None)


def _alert_body(status: str, details: dict[str, list[str]]) -> str:
    parts = [status]
    for label in ("区間", "理由", "備考"):
        values = details.get(label, [])
        if values:
            parts.append(f"{label}: {' / '.join(values)}")
    return " / ".join(part for part in parts if part)


def _em_level(block: Tag) -> str:
    classes = block.get("class", [])
    if not isinstance(classes, list):
        return ""
    return next(
        (
            class_name
            for class_name in classes
            if isinstance(class_name, str) and class_name.startswith("emLv")
        ),
        "",
    )


def _parse_meitetsu_status_diagnostics(
    html: str,
) -> tuple[list[str], dict[str, str], list[dict[str, Any]], bool]:
    soup = BeautifulSoup(html, "html.parser")
    alerts: list[str] = []
    level_by_alert: dict[str, str] = {}
    issues: list[dict[str, Any]] = []
    blocks = soup.select("div.emInfo")

    for index, block in enumerate(blocks):
        level = _em_level(block)
        if level and level not in KNOWN_EM_LEVELS:
            issues.append({"reason": "unknown_emLv", "level": level, "block_index": index})

        heading = block.find("h2")
        status = _clean_text(heading.get_text(" ", strip=True) if heading else "")
        block_text = _clean_text(block.get_text(" ", strip=True))
        if not status:
            issues.append({"reason": "missing_h2", "level": level, "block_index": index})
            continue
        if any(marker in status for marker in NORMAL_STATUS_MARKERS):
            continue
        if not any(marker in block_text for marker in ABNORMAL_STATUS_MARKERS):
            continue

        details = _detail_rows(block)
        _merge_important_remarks(block, details)
        lines = details.get("路線", [])
        sections_by_line: dict[str, list[str]] = {}
        if not lines and any(marker in status for marker in SUSPENSION_STATUS_MARKERS):
            for section in details.get("区間", []):
                line, _, stations = section.partition(" ")
                if line.endswith("線") and stations:
                    sections_by_line.setdefault(line, []).append(section)
            lines = list(sections_by_line)

        if not lines:
            issues.append(
                {
                    "reason": "missing_line_or_section",
                    "level": level,
                    "block_index": index,
                    "status": status,
                }
            )
            continue
        if not details.get("理由"):
            issues.append(
                {
                    "reason": "missing_reason",
                    "level": level,
                    "block_index": index,
                    "status": status,
                }
            )
        for line in lines:
            line_details = details
            if line in sections_by_line:
                line_details = {**details, "区間": sections_by_line[line]}
            alert = f"名鉄 {line}: {_alert_body(status, line_details)}"
            if alert not in alerts:
                alerts.append(alert)
            if level:
                level_by_alert[alert] = level

    page_text = _clean_text(soup.get_text(" ", strip=True))
    recognized_normal = any(marker in page_text for marker in NORMAL_STATUS_MARKERS)
    service_info_only = not blocks and any(marker in page_text for marker in SERVICE_INFO_MARKERS)
    if not alerts and not issues and not recognized_normal and not service_info_only:
        reason = "missing_emInfo" if not blocks else "alerts_empty"
        issues.append({"reason": reason})

    return alerts, level_by_alert, issues, recognized_normal or service_info_only


def parse_meitetsu_status_snapshot(html: str) -> tuple[list[str], dict[str, str]]:
    alerts, level_by_alert, _issues, _recognized_empty = _parse_meitetsu_status_diagnostics(html)
    return alerts, level_by_alert


def parse_meitetsu_status(html: str) -> list[str]:
    alerts, _level_by_alert = parse_meitetsu_status_snapshot(html)
    return alerts


def get_meitetsu_status_snapshot() -> tuple[list[str], str, datetime | None, dict[str, str]]:
    response = requests.get(
        URL,
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=15,
        allow_redirects=True,
    )
    response.raise_for_status()
    response.encoding = "utf-8"

    updated_at = None
    last_modified = response.headers.get("Last-Modified")
    if last_modified:
        try:
            updated_at = parsedate_to_datetime(last_modified)
        except (TypeError, ValueError):
            pass

    html = response.text
    try:
        alerts, level_by_alert, issues, _recognized_empty = _parse_meitetsu_status_diagnostics(html)
    except Exception as exc:
        save_railway_debug_dump(
            source="meitetsu",
            request_url=URL,
            final_url=response.url,
            status_code=response.status_code,
            reason="parser_exception",
            html=html,
            details={"error": f"{type(exc).__name__}: {exc}"},
        )
        raise

    if issues:
        primary = issues[0]
        details: dict[str, Any] = {"issues": issues}
        if primary.get("level"):
            details["level"] = primary["level"]
        save_railway_debug_dump(
            source="meitetsu",
            request_url=URL,
            final_url=response.url,
            status_code=response.status_code,
            reason=str(primary["reason"]),
            html=html,
            details=details,
        )
    return alerts, response.url, updated_at, level_by_alert


def get_meitetsu_status() -> list[str]:
    alerts, _source_url, _updated_at, _level_by_alert = get_meitetsu_status_snapshot()
    return alerts


if __name__ == "__main__":
    print(get_meitetsu_status_snapshot())
