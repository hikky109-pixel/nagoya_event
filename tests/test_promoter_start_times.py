from datetime import datetime

from scrapers import jailhouse, sundayfolk


class FakePage:
    def __init__(self, *pages):
        self.pages = iter(pages)

    def goto(self, _url, **_kwargs):
        self.html = next(self.pages)

    def content(self):
        return self.html


def test_sundayfolk_selects_start_on_the_target_date(monkeypatch):
    monkeypatch.setattr(sundayfolk, "_sundayfolk_health_messages", lambda _: [])
    calendar = """
    <div id="d20261222"><table><tr>
      <td>Artist</td><td><a href="/event">Tour</a></td><td></td>
      <td>IGアリーナ</td><td><img alt="名古屋"></td>
    </tr></table></div>
    """
    detail = """
    <p class="livloginfo_gaiyo">
      2026/12/21(月) 16:00 (15:00 開場)<br>
      2026/12/22(火) 開場17:00 / 開演18:00<br>
      2026/12/22(火) 20:00 (19:30 開場)<br>
      2026/12/22(火) 開場21:00<br>
      2026/12/23(水) 18:30
    </p>
    """
    events, _ = sundayfolk.scrape_sundayfolk_with_health(
        FakePage(calendar, detail), datetime(2026, 12, 22),
    )

    assert [event["time"] for event in events] == ["18:00", "20:00"]


def test_jailhouse_selects_start_on_the_target_date(monkeypatch):
    monkeypatch.setattr(jailhouse, "_jailhouse_health_messages", lambda _: [])
    calendar = """
    <div class="row">
      <div class="day" data-date="2026/12/22"></div>
      <ul class="layout"><li><a href="/event">
        <p class="title">Tour</p><p class="other">Artist</p>
        <p class="place">IGアリーナ</p>
      </a></li></ul>
    </div>
    """
    detail = """
    <div class="live-info"><p>2026年12月21日（月） OPEN PM 5:00 / START PM 6:00</p></div>
    <div class="live-info">
      <p>2026年12月22日（火） OPEN PM 6:00 / START PM 7:00</p>
      <p>2026年12月23日（水） OPEN PM 7:00 / START PM 8:00</p>
    </div>
    """
    events, _ = jailhouse.scrape_jailhouse_with_health(
        FakePage(calendar, detail), datetime(2026, 12, 22),
    )

    assert [event["time"] for event in events] == ["19:00"]


def test_jailhouse_does_not_borrow_start_from_another_date():
    soup = jailhouse.BeautifulSoup("""
    <div class="live-info">
      <p>2026年12月21日（月） START PM 6:00</p>
      <p>2026年12月22日（火） OPEN PM 6:00</p>
    </div>
    """, "html.parser")

    assert jailhouse._jailhouse_start_time(soup, datetime(2026, 12, 22)) == "未定"


def test_jailhouse_keeps_unambiguous_undated_time():
    soup = jailhouse.BeautifulSoup(
        '<div class="live-info">OPEN AM 11:00 / START PM 12:00</div>', "html.parser"
    )

    assert jailhouse._jailhouse_start_time(soup, datetime(2026, 12, 22)) == "12:00"
