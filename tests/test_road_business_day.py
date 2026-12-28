from datetime import date

import main


def road(day, time, title, note="交通規制"):
    return {"date": day, "time": time, "title": title, "venue": "熱田神宮周辺", "note": note}


def test_atsuta_new_year_traffic_restriction_in_previous_morning_notice(monkeypatch):
    rows = [
        road("2027/01/01", "05:59", "早朝の取締", "オービス"),
        road("2027/01/01", "00:00", "熱田神宮 初詣交通規制"),
        road("2027/01/01", "06:00", "朝の規制"),
        road("2027/01/01", "", "時刻未定の規制"),
        road("2026/12/31", "", "大みそかの規制"),
    ]
    monkeypatch.setattr(main, "load_road_google_sheet_events", lambda: rows)
    dec31, jan1 = date(2026, 12, 31), date(2027, 1, 1)
    message = main.build_road_message(main.load_road_events(dec31), dec31)
    assert "交通規制 翌00:00〜" in message
    assert "オービス 翌05:59〜" in message
    assert message.index("大みそかの規制") < message.index("熱田神宮 初詣交通規制") < message.index("早朝の取締")
    assert [row["title"] for row in main.load_road_events(jan1)] == ["朝の規制", "時刻未定の規制"]
    assert rows[1]["date"] == "2027/01/01"


def test_monthly_orbis_followup_uses_business_day_and_deduplicates(monkeypatch, tmp_path):
    business_day = date(2027, 1, 1)
    title = "可搬式オービス"
    rows = [
        road("2027-01-01", "00:00", title, "オービス"),
        road("2027-01-01", "", title, "オービス"),
        road("2027-01-02", "00:00", title, "オービス"),
        road("2027-01-02", "06:00", title, "オービス"),
        road("2027-01-02", "01:00", "規制"),
    ]
    monkeypatch.setattr(main, "LOG_DIR", tmp_path)
    monkeypatch.setattr(main, "DRY_RUN", False)
    monkeypatch.setattr(main, "load_road_google_sheet_events", lambda: rows)
    posts = []
    monkeypatch.setattr(main, "_post_road_events", lambda events, _: posts.extend(events) or True)
    (tmp_path / "road-orbis-2027-01-01.json").write_text(
        '[["熱田神宮周辺", "可搬式オービス"]]', encoding="utf-8"
    )

    assert main.send_road_traffic_info(business_day, orbis_followup=True)
    assert [(row["date"], row["time"]) for row in posts] == [("2027-01-02", "00:00")]
    assert not main.send_road_traffic_info(business_day, orbis_followup=True)


def test_atsuta_spot_rows_render_on_actual_business_days(monkeypatch):
    new_year_eve = road("2026-12-31", "23:00", "熱田神宮初詣交通規制（元日3時まで）", "スポット")
    new_year_day = road("2027-01-01", "09:30", "熱田神宮初詣交通規制", "スポット")
    monkeypatch.setattr(main, "load_road_google_sheet_events", lambda: [new_year_eve, new_year_day])

    dec31, jan1 = date(2026, 12, 31), date(2027, 1, 1)
    eve = main.build_road_message(main.load_road_events(dec31), dec31)
    day = main.build_road_message(main.load_road_events(jan1), jan1)

    assert "📌 スポット" in eve
    assert "23:00〜 熱田神宮初詣交通規制（元日3時まで）" in eve
    assert "09:30〜 熱田神宮初詣交通規制" in day
    assert "元日3時まで" not in day
