from tools.ai.get_meitetsu_status import parse_meitetsu_status_snapshot


def test_suspension_with_section_only_survives_alongside_delays():
    html = """
    <div class="emInfo emLv01">
      <h2>運転見合せ</h2>
      <table>
        <tr><th>区間</th><td><ul>
          <li><span>名古屋本線 新安城駅～豊明駅間</span></li>
          <li><span>蒲郡線 蒲郡駅～吉良吉田駅間</span></li>
        </ul></td></tr>
        <tr><th>理由</th><td><dl><dt>運転規制</dt><dd></dd></dl></td></tr>
      </table>
    </div>
    <div class="emInfo emLv02">
      <h2>遅延・一部運休</h2>
      <table>
        <tr><th>路線</th><td><ul><li>名古屋本線</li><li>空港線</li></ul></td></tr>
        <tr><th>理由</th><td><dl><dt>運転規制の影響</dt></dl></td></tr>
      </table>
    </div>
    """
    alerts, levels = parse_meitetsu_status_snapshot(html)

    assert alerts == [
        "名鉄 名古屋本線: 運転見合せ / 区間: 名古屋本線 新安城駅～豊明駅間 / 理由: 運転規制",
        "名鉄 蒲郡線: 運転見合せ / 区間: 蒲郡線 蒲郡駅～吉良吉田駅間 / 理由: 運転規制",
        "名鉄 名古屋本線: 遅延・一部運休 / 理由: 運転規制の影響",
        "名鉄 空港線: 遅延・一部運休 / 理由: 運転規制の影響",
    ]
    assert [levels[alert] for alert in alerts] == ["emLv01", "emLv01", "emLv02", "emLv02"]
