---
name: ingest
description: raw/ 配下のソース（PDF論文・Web記事・メモ・進捗）を読み、要約ページを作成し、概念/手法/課題/トピック/索引/ログを更新してWikiに統合する。新しい論文・記事・メモを取り込みたいときに使う。
---

# ソースをWikiに取り込む (Ingest)

`raw/` 配下のソースを読み込み、`CLAUDE.md` のスキーマに従ってWikiへ統合する。
1回の ingest は通常 **5〜15ページ**に波及する。

## 0. 準備

セッション開始チェックリスト（`CLAUDE.md` §10）が未実施なら先に行う: `wiki/log.md` の先頭（新しい順・`grep "^## " wiki/log.md | head`）と `wiki/index.md` を読む。

## 1. ソースの特定

- `$ARGUMENTS` にファイル名があればそれを使う。
- 無ければ `raw/papers/`・`raw/web/`・`raw/memos/`・`raw/progress/` を一覧し、最も新しい未取り込みファイル（`wiki/log.md` の ingest 履歴に無いもの）を提案、または人間に選ばせる。
- 種別（`kind`）を判定: `papers/`→paper、`web/`→web、`memos/`→memo、`progress/`→progress。

## 2. ソースを読む（種別ごとに手順が異なる）

> 読み方の正準手順は **`read-raw-sources` skill（raw ソースの読み方）** にある。全 skill 共通なので、迷ったらそちらに従う。

- **PDF論文**: **`read-raw-sources` §2 の2パス抽出を必ず行う**。単一の方式では本文か表のどちらかが必ず壊れるため、両方をスクラッチパッドへ出力してから読む。
  ```bash
  SP=<スクラッチパッド>
  pdftotext          raw/papers/<citekey>.pdf "$SP/<citekey>.txt"         # 本文の通読用（段組が正しい順序）
  pdftotext -layout  raw/papers/<citekey>.pdf "$SP/<citekey>.layout.txt"  # 表・数値の回収用（列が揃う）
  ```
  - **本文は `.txt`（素）で読む** — `-layout` の本文は左右カラムが同一行に混線し、文を読み落とす／取り違える。
  - **表の数値は `.layout.txt` から取る** — `.txt` 側の表は崩壊しているので信用しない。要約に転記する数値はこちらが根拠。
  - 20ページ超なら **abstract → intro → conclusion** を先に読み、全体像を掴んでから method / results を読む。
  - **Readツール（ページ画像）は `read-raw-sources` §3 の場合に限る** — 図が要点を握るとき、2パスの両方で崩れる複雑な表、スキャンPDF。該当ページだけを開く（`raw/assets/` に切り出された図があれば併読）。
  - `raw/` は読み取り専用（例外は §3.1 の PDF リネームのみ）。抽出テキストを `raw/` に置かない。
- **Web記事**: `raw/web/*.md`（Web Clipper等で取り込み済みmarkdown）を読む。インライン画像は本文を読んだ後に必要なものだけ別途確認。`raw/` にまだ無くURLだけ与えられた場合は WebFetch で取得し、人間に「`raw/web/` に保存してよいか」確認の上で保存（rawは人間がキュレートする層なので原則は人間に促す）。
- **メモ**: `raw/memos/*.md` を読む。メモは「自分の思考」なので、要約より **構造化**（どの課題・どのアイデアに関係するか）を重視する。
  自分の実験の記録なら、`experiments/` を使っている場合は、該当ページを更新し（無ければ作り）、ほかのページは補足に留める（CLAUDE.md §3.9）。

## 3. citekey を決める

`CLAUDE.md` §5の規則で `citekey` を生成（例 `vaswani2017attention`）。人間に確認・調整を促す。
論文なら `raw/refs.bib` に対応BibTeXエントリがあるか確認。**無ければ ingest の最後に追記**する（§8）。

### 3.1 PDF を citekey 名にリネームする（PDF の ingest 時のみ）

`raw/` を書き換えない原則（`CLAUDE.md` §0 不変ルール1）の**唯一の例外**。ファイル名を `CLAUDE.md` §5 の citekey に揃え、`raw/papers/<citekey>.pdf` ↔ `wiki/sources/<citekey>.md` ↔ `refs.bib` の鎖を名前だけで辿れるようにする。

- **対象**: `raw/papers/` の PDF で、ファイル名が `<citekey>.pdf` でないもの。PDF 以外（XML・Web・メモ・進捗）と、今回の ingest 対象でないファイルには適用しない。
- **タイミング**: citekey が確定してから（対話モードなら人間の確認後）、ソースページを書く前に行う。
- **手順**:
  ```bash
  mv -n raw/papers/<元の名前>.pdf raw/papers/<citekey>.pdf   # -n: 既存ファイルを上書きしない
  head -c 4 raw/papers/<citekey>.pdf                          # → %PDF
  pdfinfo   raw/papers/<citekey>.pdf | grep Pages              # → リネーム前と同じページ数
  ```
  - `<citekey>.pdf` が既にあれば**中止して人間に報告**する（別論文との citekey 衝突か、重複取り込みの疑い）。
- **許されるのはリネームだけ**。内容の編集・変換・圧縮・削除はしない。
- **記録**: 以降のページ（`sources[].resource`）と `refs.bib` は新しいパスで参照する。`wiki/log.md` の Ingest エントリに「`<元の名前>.pdf` → `<citekey>.pdf`」を書く。

## 4. 要点を人間と確認（対話モード時）

以下を提示し、「この理解で合っているか / 強調・省略したい点はあるか」を尋ねる:
- 中心の課題（Problem）
- 鍵となる手法（Method）
- 主要な結果・主張（Results）
- 注目すべき限界（Limitations）
- 既存Wikiとの関係（似た source、関連 concept/problem）

> バッチ取り込み（多数を一気に）を指示された場合はこの対話を省略し、最後にまとめて報告する。

## 5. ソースページを書く

`wiki/sources/<citekey>.md` を `CLAUDE.md` §3.1 のスキーマで作成。
- frontmatter を完全に埋める。`type`（OKF必須）・`title`・`description`（日本語一行）・`generated: { by: claude-code/<model>, at: <ISO 8601 + offset> }`・`root`（`CLAUDE.md` §3.0 のプロジェクト root 名）を必ず入れる。`root` は**本 skill が作る全ページ共通で常にこの値**（§6・§7 の concept/method/problem ページも同じ。`CLAUDE.md` §3.0）。`stage`（`to-read`/`skimmed`/`read`/`deep-read`）と `status`（OKF lifecycle。既定 `stable`、骨組みだけなら `draft`）を取り違えない（`CLAUDE.md` §3.0）。
- **provenance は frontmatter の `sources`**（`CLAUDE.md` §4.1）。ソースページ自身は一次資料を指す: `- { id: <citekey>, resource: ../../raw/papers/<citekey>.pdf, title: "..." }`。
- `concepts`/`methods`/`problems`/`entities` は**横の関係**なので **Concept ID** の素スカラ（例 `concepts/self-attention`）で記す。
- 本文の相互参照は**相対 markdown リンク**（例 `[title](../concepts/self-attention.md)`）。**`## 引用 (Citations)` 節は作らない**（v0.2 で廃止）。Wiki にページが無い外部資料を引くときは `sources` にエントリを足し `[^id]` 脚注で紐付ける（§4.2）。
- 本文 `## 自分の研究との接続` で、**この論文が我々に突きつける課題**を言語化する。これが課題抽出の起点。

## 6. concept / method / entity ページを更新・作成

**まず、source の何をどこへ移すかを決める。**

| source にある内容 | 移す先 |
|---|---|
| 手順、式、閾値、既定値、前提、計算量 | method |
| 性能の数値（データ・条件・比較対象とともに） | method の「長所と短所」。手法どうしの比較は topic の表 |
| 失敗する条件、著者が認める限界 | method の「短所」と、problem の「アプローチと限界」 |
| 定義、用語の揺れ、文献ごとに違う基準値 | concept（違いは対照表に） |
| ツール・データの版、規模、正解の与え方、偏り、使うときの注意 | entity |
| 立場の違い、前後関係 | topic |

移すのは、**手法を選ぶ・使う・引用する判断が変わる内容**だけにする。それ以外は source に置き、リンクする。
移し終えたら source の「手法」「結果」「限界」を見直し、判断が変わる内容が移し漏れていないかを確かめる。

**移すときに落としやすいもの**（`CLAUDE.md` §9。移送は、数値を正しく写しても**まわりの文で意味が変わる**）:

- **出典は、箇条書き 1 項目・表 1 行ごとに付ける。** 節の冒頭に 1 つではない。節・図表の番号まで書く（「Fig. 4b」「Methods「Genotyping at genes」」）。
- **原文の断定の強さを保つ。** unlikely を「避けられる」に、we suspect を「必要である」にしない。短く言い切りたくなる「使いどころ」「長所と短所」で特に破れる。
- **「精度」と書かず、指標の名前を書く**（recall / precision / 存在比の誤差）。同じ論文でもデータセットごとに指標が違い、**指標が変われば結論の向きも変わりうる**。
- **既定値は、その手法自身の値を書く。** 論文が挙げているのが比較対象の既定値であることは多い。無ければ「本文に記載なし」とし、比較対象の値は他者のものと断って添える。
- **source の「限界・批判的検討」「自分の研究との接続」から移す推論は、「我々の整理」と明記する。** 移した先では出典リンクが付くので、著者が書いていないことまで原論文の主張に見える。「著者の推奨」と「我々の整理」は項目を分ける。
- **雛形の説明文を本文に貼らない。** `CLAUDE.md` §3.x の本文構成は書き手への指示であって、ページの中身ではない（`/lint` が機械的に検出する）。

このソースが導入・使用・拡張する主要な概念/手法ごとに:
- 既存ページがあれば、**末尾に段落を足すのではなく、該当する節を書き直して統合する**。新しい文献が次のどれに当たるかを見て、入れる節を決める。
  - 値・条件・手順が増えた → その節に加える
  - 既存の記述と食い違う → 両論を併記し、違いを生む条件（データ、版、設定）を書く
  - 近い手法・概念との違いが分かった → 比較の表か文に加える
  - どれにも当たらない → 本文は変えず、「関連ソース」に 1 行足す

  いずれの場合も `sources` に `- { id: <citekey>, resource: ../sources/<citekey>.md, title: "...", relation: key-source }` を追加し、`generated.at` を更新する。
- **「（日付 追記）」のような節を作らない。** 経緯は `wiki/log.md` に書く。
- 同じことを扱う文献が **3 本以上**になったら、文献ごとの説明の羅列をやめ、**比べる軸を決めて表にまとめ直す**。
- 無ければ `wiki/concepts/<slug>.md` または `wiki/methods/<slug>.md` を新規作成（`title`/`description`/`generated` を必ず付与）。骨組みだけの stub なら `status: draft` を付ける。
- **本文は `CLAUDE.md` §3.2 / §3.3 の「本文構成」に従う。** 見出しだけ置いて中身を薄く済ませない。とくに method ページでは、**閾値・ハイパーパラメータの値と既定値、計算量または実測速度、前提**を原論文から拾う。無い項目は `CLAUDE.md` §9 の 3 通り（「原論文に記載なし」＝本文と補足の両方を読んだ／「本文に記載なし、補足は未確認」／「未確認」）で書き分ける。
- **ページの中心の主張が総説・サーベイ・自分のメモだけに依るときは、`status: draft` にする**（`CLAUDE.md` §9）。一次文献を読むまで `stable` に上げない。読むべき一次文献は `## 参考文献 (Bibliography)` に挙げる。**周辺の表が一次文献由来でも、定義や中心の数値がメモ由来なら `draft`** である。**自分で定義した概念は対象外**（§9）。**プレプリントは一次文献なので `draft` に当たらない**が、`## 概要` か `## 要点` の冒頭に DOI と版を書く（査読版で数値が変わりうるため）。
- 書き終えたら `CLAUDE.md` §9 の「薄いページの兆候」と照合する。

**entity（ツール・データセット・ベンチマーク）**
- この文献が**作った、または評価の中心に使った**ものだけを対象にする。名前が出ただけのものは作らない。
- 既存ページには、新しく分かった版・規模・注意点・評価結果を、該当する節に統合する。
- 本文は `CLAUDE.md` §3.4 の「本文構成」に従う。

## 7. problem ページを更新・作成（研究の核）

- このソースが扱う既存課題があれば `addressed_by` に追加し、「これまでのアプローチと限界」表に1行追加。
- ソースの限界・未解決点から **新しい課題が見えたら** `wiki/problems/<slug>.md` を作成し、`sources` に `- { id: <citekey>, resource: ../sources/<citekey>.md, relation: arising-from }` を入れる。`severity` と `stage`（`open` 等）を付ける。

## 8. topic / overview / refs.bib を更新

- 関連する `wiki/topics/<slug>.md` の thesis・timeline を更新（無く、かつ系譜を成すテーマなら新規作成を提案）。
- 領域の高レベル像が変わる重要ソースなら `wiki/overview.md` の該当節を改訂。
- 論文の場合、`raw/refs.bib` に BibTeX エントリが無ければ追記（citekey一致）。

## 9. 矛盾チェック

このソースの主張が既存ページと矛盾しないか確認。矛盾があれば**消さずに両論併記**し、該当ページに `> **警告:** 矛盾: ...（[title](相対パス.md)）` を追記する。

## 10. wiki/index.md と wiki/log.md を更新

- `wiki/index.md`（OKF §8）: 該当カテゴリの箇条書きに `* [title](sources/<citekey>.md) - description （kind / stage: read）` を追加、新規 concept/problem/idea も該当節に追加、冒頭の集計行と日付を更新。frontmatter は `okf_version: "0.2"` のみ。
- `wiki/log.md`（OKF §9）: **新しい順**。当日の `## YYYY-MM-DD` 見出しが無ければ先頭に作り、その下に追記:
  ```markdown
  ## YYYY-MM-DD
  * **Ingest**: <タイトル>（`raw/<path>`）。Touched: [x](sources/x.md), [y](concepts/y.md)（作成・更新した全ページ）。Takeaways: (2-3点)。Notes: 矛盾・フォローアップ。
  ```

## 11. 報告

作成・更新した全ファイルを一覧で報告。抽出した課題があれば「`/idea` で展開しますか？」と提案。

## Args
`$ARGUMENTS` — 任意。`raw/` 内のファイル名/パス。空なら未取り込みファイルを提案する。
