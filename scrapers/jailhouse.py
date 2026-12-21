from utils import is_wanted_venue

from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re
import unicodedata

from tools.common.scraper_health import (
    build_admin_warning_message,
    check_selector_count,
    check_structure_hash,
    has_major_warning,
)


def _jailhouse_health_messages(soup):
    messages = []
    day_selector = ".day[data-date]"
    event_selector = "ul.layout > li"
    messages.extend(
        check_selector_count(
            "jailhouse",
            soup,
            day_selector,
            "days",
            min_count=1,
        )
    )
    messages.extend(
        check_selector_count(
            "jailhouse",
            soup,
            event_selector,
            "events",
            min_count=1,
            drop_ratio=0.8,
        )
    )
    fragment_nodes = soup.select(".day[data-date], ul.layout > li")
    messages.extend(
        check_structure_hash(
            "jailhouse",
            "\n".join(str(node) for node in fragment_nodes),
            "calendar",
        )
    )
    if has_major_warning(messages, "jailhouse"):
        messages.append(
            build_admin_warning_message(
                "JAILHOUSE",
                {
                    "日付": len(soup.select(day_selector)),
                    "イベント": len(soup.select(event_selector)),
                },
            )
        )
    return messages


_PERFORMANCE_DATE = re.compile(r"(?<!\d)(\d{4})[年/](\d{1,2})[月/](\d{1,2})(?!\d)")
_START_CLOCK = re.compile(r"\bSTART\s*:?\s*(AM|PM)\s*(0?[1-9]|1[0-2]):([0-5]\d)(?!\d)", re.IGNORECASE)


def _jailhouse_start_time(soup, target_date):
    target = (target_date.year, target_date.month, target_date.day)
    dated_starts = []
    undated_starts = []
    has_dates = False

    for block in soup.select("div.live-info"):
        text = unicodedata.normalize("NFKC", block.get_text(" ", strip=True))
        dates = list(_PERFORMANCE_DATE.finditer(text))
        if dates:
            has_dates = True
        else:
            undated_starts.extend(_START_CLOCK.finditer(text))

        for index, date_match in enumerate(dates):
            if tuple(map(int, date_match.groups())) != target:
                continue
            end = dates[index + 1].start() if index + 1 < len(dates) else len(text)
            dated_starts.extend(_START_CLOCK.finditer(text, date_match.end(), end))

    matches = dated_starts if has_dates else undated_starts
    if not matches or (not has_dates and len(matches) != 1):
        return "未定"

    ampm, hour, minute = matches[0].groups()
    hour = int(hour) % 12 + (12 if ampm.upper() == "PM" else 0)
    return f"{hour:02d}:{minute}"


def scrape_jailhouse_with_health(page, target_date):
    events = []

    url = f"https://www.jailhouse.jp/live-calendar/?cal_y={target_date.year}&cal_m={target_date.month}"
    target_str = target_date.strftime("%Y/%m/%d")

    try:
        page.goto(url, wait_until="networkidle")
    except Exception as exc:
        messages = [
            "scraper_health_warning: "
            f"jailhouse HTML取得失敗 error={type(exc).__name__} url={url}",
            build_admin_warning_message(
                "JAILHOUSE",
                {"日付": 0, "イベント": 0},
            ),
        ]
        return [], messages

    soup = BeautifulSoup(page.content(), "html.parser")
    health_messages = _jailhouse_health_messages(soup)

    day = soup.select_one(f'.day[data-date="{target_str}"]')
    if not day:
        return events, health_messages

    row = day.find_parent("div", class_="row")
    if not row:
        return events, health_messages

    for li in row.select("ul.layout > li"):
        title_tag = li.select_one("p.title")
        other_tag = li.select_one("p.other")
        place_tag = li.select_one("p.place")
        link_tag = li.select_one("a")

        title = title_tag.get_text(" ", strip=True) if title_tag else ""
        artist = other_tag.get_text(" ", strip=True) if other_tag else ""
        venue = place_tag.get_text(" ", strip=True) if place_tag else "JAILHOUSE"

        if not title:
            continue

        time_text = "未定"

        if link_tag and link_tag.get("href"):
            detail_url = urljoin("https://www.jailhouse.jp", link_tag.get("href"))

            try:
               page.goto(
                    detail_url,
                    wait_until="domcontentloaded",
                    timeout=15000
               )
            except Exception:
                 print(f"JAILHOUSE詳細取得失敗: {detail_url}")
                 continue

            detail_soup = BeautifulSoup(
                 page.content(),
                 "html.parser"
    )

            time_text = _jailhouse_start_time(detail_soup, target_date)

        full_title = title
        if artist:
            full_title += f" / {artist}"
            
        if not is_wanted_venue(venue):
            print(f"JAILHOUSE除外: {venue} | {full_title}")
            continue

        events.append({
            "time": time_text,
            "venue": venue,
            "title": full_title,
            "_artist": artist,
            "_promoter_title": title if artist else "",
            "source": "jailhouse",
        })

    return events, health_messages


def scrape_jailhouse(page, target_date):
    events, _messages = scrape_jailhouse_with_health(page, target_date)
    return events
