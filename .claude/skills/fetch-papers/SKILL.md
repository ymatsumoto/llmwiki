---
name: fetch-papers
description: 参考文献リスト（DOI/URL を含むテキスト/markdown）から open-access PDF を curl で raw/papers/ に自動ダウンロードし、続けて /ingest で Wiki に取り込む。Gemini Deep Research 等の出力の文献リストを一括取り込みたいときに使う。
---

# 参考文献リストから PDF を取得して取り込む (Fetch & Ingest)

与えられたテキスト/markdown（例: `Gemini_DeepResearch_Result.md`）の参考文献リストから **DOI / URL を抽出**し、**open-access の PDF だけ**を `curl` で `raw/papers/` にダウンロードして、**`/ingest` で Wiki に統合**する。

> 専用 Python スクリプトは作らない。取得は `curl` + 公開 API（Unpaywall / Europe PMC / Crossref / doi.org の `citation_pdf_url`）で行う。依存は `curl`・`jq`（JSON パース）・`poppler-utils`（PDF 検証の `pdfinfo`）のみで、いずれも devcontainer にビルド時導入済み。取り込んだ PDF の**読み方**は `read-raw-sources` skill に従う。

## 原則（守ること）
- **open-access のみ**。paywall を回避しない（sci-hub 等は使わない）。取得不可は「要手動入手」として正直に報告する。
- **ダウンロードに人間の確認は要らない**（`CLAUDE.md` §0 不変ルール1。2026-12-17 に人間が許可）。取得したら、何を取れて何を取れなかったかを**事後に報告**する。
- **既にあるファイルを上書き・削除しない。** 同じ文献の別の版（プレプリントと査読版など）を足すときは別のファイル名にし、どちらがどの版かをソースページに書く。
- **壊れたファイルを `raw/` に置かない。** 先にスクラッチパッドへ落とし、PDF であることを確かめてから `raw/papers/` へ移す（手順3の検証）。
- **bot 対策（Cloudflare 等）は回避しない。** チャレンジ HTML が返ったら、その経路は「使えない」と記録して別の OA 経路に移る。
- 礼儀: User-Agent を付け、`--max-time` を設定し、リクエスト間に `sleep 1`。失敗を連打しない。
- Unpaywall は有効な email 必須。既定は `ymatsumoto@mats.ist.osaka-u.ac.jp`（引数で上書き可）。

## 手順

### 1. 入力の特定と DOI/URL 抽出
- 引数のファイルパスを使う。無ければ作業ディレクトリ直下や `raw/memos/` の最近の `.md` を提示して選ばせる。
- ファイルを Read し、**DOI と直リンク URL を抽出**:
  - DOI 正規表現: `10\.\d{4,9}/[^\s"'<>)\]}]+`（末尾の `. , ; ) ]` は除去）。`doi.org/…`・`dx.doi.org/…` も剥がして DOI 本体に正規化。重複除去。
  - URL: `.pdf` 直リンク、`biorxiv.org`/`ncbi.nlm.nih.gov/pmc`/`europepmc.org` などの記事 URL も拾う。
  - 補助: `grep -oE '10\.[0-9]{4,9}/[^ "'\''<>)\]}]+' <file> | sed 's/[.,;]\+$//' | sort -u`
- 抽出結果（DOI/URL のリスト）を**件数つきで提示**。

### 2. 重複除外（既存 Wiki と照合）
- 既に取り込み済み/取得済みを除く:
  - `raw/refs.bib` の DOI（`grep -i doi raw/refs.bib`）と照合。
  - `wiki/sources/*.md` frontmatter の `resource:`（DOI/URL）と照合。
  - `raw/papers/` の既存ファイル。
- 「新規 N 件 / 既存 M 件（スキップ）」を提示。**ここで人間に「この新規 N 件を取得してよいか」確認**（raw 層のキュレーション）。

### 3. 各 DOI → OA PDF を解決してダウンロード
新規 DOI ごとに、以下の**優先チェーン**で PDF URL を1つ得る。得られたら `curl` で `raw/papers/<name>.pdf` に保存。

1. **Unpaywall**（最優先・横断的）:
   ```bash
   curl -s "https://api.unpaywall.org/v2/<DOI>?email=<EMAIL>" \
     | jq -r '.oa_locations[]? | [.host_type, (.url_for_pdf // "-"), .url] | @tsv'
   ```
   **`best_oa_location` だけに絞らず `oa_locations` を全部見る。** 出版社版が bot 対策で落とせなくても、機関リポジトリ版が取れることが多い（例: `kavvas2022aleadaptation` は mSystems/PMC 版がどちらも取れず、`host_type: repository` の UC eScholarship にあった査読済み版で取得できた）。
2. **Europe PMC の REST API**（生物医学。PMCID の解決と**補足ファイル**に使う）:
   ```bash
   PMCID=$(curl -s "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI:<DOI>&format=json" \
     | jq -r '.resultList.result[0].pmcid // empty')
   ```
   PMCID が取れたら本文 XML（`.../<SOURCE>/<ID>/fullTextXML`）と**補足ファイル**（§3.1）が引ける。
   > **警告: Europe PMC は PDF の取得経路としては使えない（2026-11-19 確認）。** 旧版の本 skill が「検証済みの正しい形式」としていた `https://europepmc.org/articles/<PMCID>?pdf=render` は、Web 側ホスト `europepmc.org` が Cloudflare のブラウザチャレンジを返すようになったため**機能しない** — `curl` には 5,519 B の `Just a moment...` HTML が降ってくる（3 論文すべてで再現）。REST の `.../<PMCID>/fullTextPDF` も 404。**PDF は 1・3・4・5 で取る。** 一方 **API ホスト `www.ebi.ac.uk` の REST（search / fullTextXML / supplementaryFiles）はチャレンジ無しで正常**なので、ここだけは従来どおり使える。

   > **警告: PMC 本体（`pmc.ncbi.nlm.nih.gov/articles/<PMCID>/pdf/`）も同様に不可。** 1,817 B の `Preparing to download ...` 中間ページが返り、JS が設定する secure cookie を要求する。旧 OA Web Service（`www.ncbi.nlm.nih.gov/pmc/utils/oa/oa.fcgi`）は 404、新ホスト版は HTML ビューアを返すので、いずれも使わない。
3. **bioRxiv/medRxiv**（DOI が `10.1101/…`）: `https://www.biorxiv.org/content/<DOI>v1.full.pdf`（v1→v2 と試す）。
4. **doi.org → citation_pdf_url**（出版社ページの meta タグ）:
   ```bash
   HTML=$(curl -sL -A "Mozilla/5.0 (research-wiki fetch-papers)" "https://doi.org/<DOI>")
   echo "$HTML" | grep -oiE '<meta[^>]+citation_pdf_url[^>]+>' | grep -oE 'https?://[^"'\'' ]+\.pdf' | head -1
   ```
5. **出版社・リポジトリの直叩き**（1〜4 が全滅したときの最後の手段）。Unpaywall の `oa_locations[].url` が指すホストを見てから選ぶ:

   | ホスト | 形式 | 実績 |
   |--------|------|------|
   | UC eScholarship | `https://escholarship.org/content/qt<ID>/qt<ID>.pdf` | `kavvas2022aleadaptation`（1.66 MB, 査読済み mSystems 版） |
   | EMBO Press | `https://www.embopress.org/doi/pdf/<DOI>` | `jozefczuk2010stress`（2.50 MB）。Wiley の `onlinelibrary.wiley.com/doi/pdfdirect/` は Cloudflare で不可 |
   | Nature | `https://www.nature.com/articles/<ID>.pdf` | `mccloskey2018evolvedko` |
- ダウンロード: `curl -sL -A "Mozilla/5.0 (research-wiki fetch-papers)" --max-time 60 -o "raw/papers/<name>.pdf" "<PDF_URL>"`、その後 `sleep 1`。
- **ファイル名**: Crossref で著者姓・年・キーワードを取り `<著者姓><年><kw>.pdf`（citekey 風, §5）にすると `raw/papers/` が読みやすい。判らなければ DOI のサフィックスを sanitize して使う。最終 citekey は /ingest が再決定し、ずれていれば /ingest がファイル名を citekey に揃える（`ingest` skill §3.1）ので厳密でなくてよい。
   ```bash
   curl -s "https://api.crossref.org/works/<DOI>" | jq -r '.message | (.author[0].family), (.published."date-parts"[0][0]), .title[0]'
   ```
- **検証**（必須、`read-raw-sources` skill §4）: 取得物が本当に PDF か確認。HTML エラーページを掴んでいないか:
  ```bash
  head -c 4 raw/papers/<name>.pdf          # → %PDF であること
  pdfinfo   raw/papers/<name>.pdf | head -8  # → ページ数・生成元が読めること
  ```
  PDF でなければ削除し「失敗」に分類。

### 3.1 補足ファイル（supplementary）を取る

対になる実測データは本文 PDF ではなく補足に入っていることが多いので、PDF と**同時に**取りに行く。Europe PMC の REST（`www.ebi.ac.uk` ホスト）を使う。

> **警告: `supplementaryFiles` は当てにならない（2026-12-25 に 4 件で確認）。** Themisto（PMC10311346）・Cliffy（PMC12667392）・counting de Bruijn graphs（PMC9528980）・PanTax（PMC12863173）で試し、**1 件も目的の補足資料を取れなかった**。症状は 3 通り:
> - **本文の図表の画像しか入っていない。** 返る zip の中身が `btad233f3.gif`・`1754tb01.gif` のような figure/table の画像で、`*_Supplementary_Data` は含まれない
> - **中央ディレクトリを欠いた壊れた zip。** 先頭は `PK\x03\x04` だが末尾の `PK\x05\x06` が無く、`zipfile` が `BadZipFile` を出す。**取得のたびにサイズが変わる**（130,555 B → 106,003 B）ので、途中で切れていると分かる
> - **HTTP 500**（Cliffy・PanTax）。また連続して叩くと **429** が返る
>
> **したがって、補足資料は出版社の記事ページから人手で入手する前提で計画する。** 自動で取れたら儲けもの、くらいに扱う。**本文は `fullTextXML` で取れる**ので、そちらとは成否を分けて考える（OA なら出版社が bot を弾いても通る。OUP・CSHL で実績あり）。

```bash
D=<空の新規ディレクトリ>                     # ダウンロード物は untrusted（環境規約）
curl -sL --max-time 120 -o "$D/supp.zip" \
  "https://www.ebi.ac.uk/europepmc/webservices/rest/<SOURCE>/<ID>/supplementaryFiles"   # 例 PMC/PMC6125682
python3 -I -c 'import sys,zipfile; print("\n".join(zipfile.ZipFile(sys.argv[1]).namelist()))' "$D/supp.zip"
```
- **`unzip` は devcontainer に入っていない**（`exit 127`）。一覧も展開も `python3 -I -c 'import zipfile ...'` で行う。
- 展開先は**その都度作る空ディレクトリ**にし、スクリプトは別の場所に置き、パスは引数で渡す。
- Nature 系は `https://static-content.springer.com/esm/art%3A<DOI エンコード>/MediaObjects/<...>_MOESM<n>_ESM.<ext>` が個別に落とせる。`MOESM3_ESM.pdf` 等が「Description of Additional Supplementary Files」であることが多く、**中身を開く前にまずこれを読む**と何が入っているか分かる。

### 4. 取得マニフェストを提示
表で報告: `参照 | DOI | 取得状況(OK/paywalled/失敗) | 保存ファイル | venue/年(Crossref)`。
- **OK** = `raw/papers/` に検証済み PDF。
- **paywalled/失敗** = OA が見つからない or PDF 検証に失敗 → 「人間が手動で `raw/papers/` に入れてください」と促す（raw は人間キュレート層）。
- バッチ件数・成功率を要約。

### 5. /ingest へ受け渡し（確認後）
- 取得結果を報告したうえで、`/ingest` に進む（取り込み自体に人間の確認は要らない）。
- 承認されたら、`/ingest` の手順で**1本ずつ順次**取り込む（共有ファイル `wiki/index.md`・`wiki/log.md`・`raw/refs.bib`・`wiki/overview.md` への書き込み競合を避けるため**並列にしない**）。多数あればサブエージェントに1本ずつ割り当てて逐次実行してよい（既存の運用パターン）。
- 各 ingest で `raw/refs.bib` の DOI と citekey を一致させる（§4）。

### 6. wiki/log.md に追記（OKF §9, 新しい順）
```markdown
## YYYY-MM-DD
* **Fetch-papers**: <ソースリスト名> — Input: <file>（抽出 DOI N 件）。Downloaded: OK K 件（citekey候補 …）/ paywalled・失敗 L 件。Ingested: /ingest 済み J 件（または「人間確認待ち」）。Notes: 手動入手が必要な文献、重複スキップ、`Data availability` が「著者請求」だった文献、機能しなかった取得経路等。
```

## 注意・限界
- OA でない論文は取得できない（設計通り）。著者最終稿が機関リポジトリや PMC にあることが多いので、まず Unpaywall の `oa_locations` を全部見る（PMC/Europe PMC の PDF は bot 対策で直接は取れない、§3-2）。
- **`is_oa: true` でも `url_for_pdf` が返らない**ことがある（Unpaywall がランディングページだけを返すケース）。`oa_locations` の他の要素、とくに `host_type: repository` を見る（§3-1）。
- **free-to-read だが OA ライセンスでない論文**（PMC で読めるが `isOpenAccess: N`）は、Europe PMC の `fullTextXML` が **404** を返す。この場合は PDF を §3-4・§3-5 で取り、`read-raw-sources` skill §2 の2パス抽出に回す。
- **PDF が取れること ≠ データが取れること。** 取り込んだら論文の **`Data availability` 節を必ず読む**。`The data that support the findings of this study are available from the corresponding author upon reasonable request.` と書かれていたら、**実測値はどこにも配布されていない**（`mccloskey2018evolvedko` が実例。アクセッション番号が1つも無く、補足 Data 1–6 にもオミクス行列は入っていなかった）。アクセッション番号（GEO `GSE…` / SRA / PRIDE `PXD…` / MetaboLights `MTBLS…`）を grep し、補足は**中身を開くまで「取れた」と判断しない**。
- 出版社サイトは bot 対策・robots があるため、`citation_pdf_url` 経由でも失敗しうる。失敗は握りつぶさず報告。
- **Unpaywall は email を要求する。** 環境によっては、人間のメールアドレスを外部サービスへ送る呼び出しが拒否される。その場合は**メール不要の経路**で代替する: Crossref（`https://api.crossref.org/works/<DOI>` の `license` と `link` で OA かどうかと PDF の URL が分かる）、Europe PMC、出版社ページの `citation_pdf_url`。**Springer/Nature の補足資料**は本文 PDF と別ファイルで、記事ページの HTML に `https://static-content.springer.com/esm/...` として並ぶ。
- **補足資料も取る**（手順は §3.1）。閾値・既定値・手順は補足にあることが多く、本文だけでは「補足は未確認」としか書けない（`CLAUDE.md` §9）。

## Args
`<file>` — 参考文献リストを含むテキスト/markdown のパス（例 `raw/memos/Gemini_DeepResearch_Result.md`）。省略時は候補を提示。任意で `email=<addr>`（Unpaywall 用）、`--no-ingest`（ダウンロードのみで /ingest しない）を受け付ける。
