# 愛知県警オービス予定・月次投入メモ（2026-12-27）

## 問題
- 愛知県警サイトはBOT排除（セキュリティ対策）のため、Oracle側BOT・Codex（チャッピー）がトップから入れない。
- 取り締まり情報の実データはHTMLではなく月別PDF/PNG。
  - 速度違反取締り（可搬式オービス）: https://www.pref.aichi.jp/police/koutsu/ko-shidou/kahansiki-sokudo.html → 月別PDF（例 R8.12kahanshiki.pdf）。実施予定日／実施予定場所の表、時刻なし、日付セル結合形式。非表示の旧月リンクがHTMLに残存し、機械的に拾うと誤取得する。
  - 県内一斉交通取締り等: カレンダーPDF（例 torishimariyoteiR8.12.pdf）＋PNG。県内取締り予定は場所記載なし（期間バナー・種別ラベルのみ）、場所があるのは可搬式オービス予定のみで、上記PDFと同一内容。
- 県警の更新は毎月1日10時頃（Xの自動投稿タイミングから推定）。

## 運用（確定）
- みゅーは毎月1日に当月の公式PDFの取得と「道路情報」への追記をまず自動で試す。失敗時は半自動ボタンを提示する。ユーザーが押したら端末のブラウザで公式PDFを開いて再試行する。対象月と抽出結果を確認できた回のみ追記し、対象月・追加件数を報告する。
- 形式は既存フォーマット維持: [date, "未定", "", venue, "可搬式オービス取締予定", "愛知県警", "予定", "オービス", カレンダーPDF URL]
- 重複チェック必須（当月分が既に入っていれば追加しない）。空更新・既存行の削除/上書きはしない。
- 「道路情報」はOracle側が使ったら「【過去】道路情報」へ移す運用。
- 2026年12月分57件は2026-12-27に投入済み（それ以前は11月分までしか入っていなかった）。

## Oracleの月初追報（2026-12-27反映）

- 朝6時の通常投稿を使い、毎月1日は追報用に当日分の送信結果を記録する。
- 毎月1日10:30 JSTから18:00 JSTまで30分間隔で、`--orbis-followup-batch` が「道路情報」の当日分を確認する。追加がなければ次の枠に持ち越し、未投稿のオービス行を追報できたら終了する。18:00が最終枠。
- [PR #3](https://github.com/hikky109-pixel/nagoya_event/pull/3) をOracle用ブランチにマージ。Oracleへの `f08f876` の反映とPython構文チェックを確認し、ユーザーがcron登録完了を報告した。cronは朝のジョブと同じ初期化を使い、`cron.log` へ出力する構成。
- 初回は2027年1月1日。MUSEの対象月・追加件数、当日分がある場合のOracle追報、次の試行で重複投稿しないことを確認する。実投稿は未確認。
- ChatGPT側の県警監視タスクは初回確認まで予備として残す。MUSEの投入とOracleの動作を確認した後に削除を判断する。

## 作業記録と次回確認（2026-12-27）

- Oracle版は [PR #3](https://github.com/hikky109-pixel/nagoya_event/pull/3) の `f08f876`。本番ブランチは `deploy/oracle-20261216`。実機でfast-forwardと `.venv/bin/python -m py_compile main.py` を確認した。
- cronは既存の朝6時ジョブと同じ `.bashrc` を読み、`cron.log` に出力する。実際のシート確認時間はコードがJSTで判定する。

```cron
*/30 * 1 * * cd /home/ubuntu/nagoya_event && /bin/bash -lc 'source /home/ubuntu/.bashrc && /home/ubuntu/nagoya_event/.venv/bin/python main.py --orbis-followup-batch' >> /home/ubuntu/nagoya_event/cron.log 2>&1
```

- Mac版は [PR #4](https://github.com/hikky109-pixel/nagoya_event/pull/4) の `0b39c3a`。Macのローカル `main` をfast-forwardし、`origin/main` と一致することを確認した。`main.py` はOracle稼働版と同じ内容。仕様は `docs/SPEC.md` に反映した。
- 模擬シートで確認済みの項目は、実行時間帯、未投入時の再試行、重複抑止、追報成功後の停止。2027年1月1日は、朝の記録、MUSEの投入結果、当日分がある場合のDiscord追報、次の確認枠で重複しないことを確認する。
- 予定がある日に追報が出なければ、当月PDFの取得結果、シートの当日分、Oracleの朝の記録とログの順で確認する。MUSEが取得に失敗した場合は半自動ボタンから再試行し、対象月と追加件数を報告する。ChatGPT側の県警監視は初回の運用確認後に削除を判断する。

## 補足
- 「オービス_可搬式」シートは場所辞書（category/city/road/direction/location/note）。2026-12-27に12月予定57行をcategory=可搬式予定で追加済み。要否は未確認。
- 場所は市区町村単位（ときに路線名）で、詳細地点・時刻は公表なし。「予告なく変更」あり。
