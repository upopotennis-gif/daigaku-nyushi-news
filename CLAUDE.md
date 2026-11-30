# 大学入試 新着情報（2027年度入学）

生徒向けの公開サイト。対象大学の入試お知らせページを毎晩巡回し、新しく出たものを要約つきで載せる。

- 公開URL：https://upopotennis-gif.github.io/daigaku-nyushi-news/ （リポジトリ upopotennis-gif/daigaku-nyushi-news、main の直下を公開）
- 毎晩の手順：`NIGHTLY.md`（Mac の定期タスクとクラウドの定期タスクの両方が読む）
- `universities.json`：対象大学と巡回先。`page`＝人が見る入試ページ、`sources`＝機械が読む一覧（html / rss / json）。URL の `{FY}` は年度、`{Y}` は暦年に置き換わる
- `crawl.py`：巡回して差分を `state/pending.json` に出す／`--apply` で反映／`--only 大学名` は確かめ用（状態を変えない）
- `generate_site.py`：`data/items.json` から `index.html` を作る。index.html は手で直さない
- `hidden.json`：載せたくないお知らせの id を並べると表示から外れる
- 大学を足す：universities.json に1件足す（最初の晩は、直近10日の日付つきのお知らせだけが出る）
- **公開リポジトリ**。生徒の名前・クラス・学校名、どの生徒がどの大学かは書かない
