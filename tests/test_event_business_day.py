from datetime import date

import pytest

from main import format_event_time, prepare_business_day_events


def event(day, start, title, **fields):
    return {"date": day, "time": start, "title": title, "venue": "熱田神宮", **fields}


def test_hatsu_ebisu_appears_once_in_previous_morning_notice():
    row = event("2027/01/05", "00:00", "初えびす", _from_spot_sheet=True)
    jan4 = date(2027, 1, 4)
    assert prepare_business_day_events([row], jan4) == [row]
    assert format_event_time(row, jan4) == "翌00:00〜"
    assert prepare_business_day_events([row], date(2027, 1, 5)) == []
    assert (row["date"], row["time"]) == ("2027/01/05", "00:00")


@pytest.mark.parametrize(
    ("business_day", "tomorrow"),
    [
        (date(2027, 1, 31), date(2027, 2, 1)),
        (date(2026, 12, 31), date(2027, 1, 1)),
    ],
)
def test_business_day_boundary_order_and_unknown_time(business_day, tomorrow):
    rows = [
        event(tomorrow.isoformat(), "06:00", "翌朝"),
        event(tomorrow.isoformat(), "05:59", "境界直前"),
        event(business_day.isoformat(), "", "当日時刻未定"),
        event(tomorrow.isoformat(), "", "翌日時刻未定"),
        event(tomorrow.isoformat(), "00:00:00", "翌日深夜"),
        event(business_day.isoformat(), "05:59", "前日通知済み"),
        event(business_day.isoformat(), "06:00", "当日朝"),
    ]
    selected = prepare_business_day_events(rows, business_day)
    assert [row["title"] for row in selected] == [
        "当日朝", "当日時刻未定", "翌日深夜", "境界直前",
    ]
    assert [format_event_time(row, business_day) for row in selected] == [
        "06:00〜", "時刻未定", "翌00:00〜", "翌05:59〜",
    ]
    assert [row["title"] for row in prepare_business_day_events(rows, tomorrow)] == [
        "翌朝", "翌日時刻未定",
    ]


def test_overnight_spot_defers_to_venue():
    spot = event("2027-01-05", "00:00", "同じ公演", _from_spot_sheet=True)
    official = event("2027-01-05", "00:00", "同じ公演", source="calendar")
    assert prepare_business_day_events([spot, official], date(2027, 1, 4)) == [official]


def test_spot_sheet_requires_confirmation(monkeypatch):
    import scrapers.utils.google_sheet_events as sheets

    class Response:
        text = (
            "date,time,venue,title,status\n"
            "2027-01-05,00:00,熱田神宮,初えびす, Confirmed \n"
            "2027-01-05,00:00,熱田神宮,下書き,draft\n"
            "2027-01-05,00:00,熱田神宮,中止,cancelled\n"
            "2027-01-05,00:00,熱田神宮,既存の停止,skip\n"
            "2027-01-05,00:00,熱田神宮,空欄,\n"
            "2027-01-05,00:00,熱田神宮,入力ミス,confirmd\n"
        )

        def raise_for_status(self):
            pass

    monkeypatch.setattr(sheets, "EVENT_SHEET_SOURCES", ["spot", "misonoza"])
    monkeypatch.setattr(sheets.requests, "get", lambda *args, **kwargs: Response())
    events = sheets.load_all_google_sheet_events()
    spot_titles = [event["title"] for event in events if event.get("_from_spot_sheet")]
    other_titles = [event["title"] for event in events if not event.get("_from_spot_sheet")]

    assert spot_titles == ["初えびす"]
    assert other_titles == ["初えびす", "下書き", "中止", "空欄", "入力ミス"]
