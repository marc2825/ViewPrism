# Blender Extensions 申請手順（オーナー用）

**ViewPrism 0.3.2** を申請するための手順です（未申請）。掲載文・画像・審査への回答案は [EXTENSION_LISTING.md](EXTENSION_LISTING.md) にあります。

## 1. 使用する ZIP

- [viewprism-0.3.2.zip](https://github.com/marc2825/ViewPrism/releases/download/v0.3.2/viewprism-0.3.2.zip) をダウンロードします。
- Windows では `certutil -hashfile viewprism-0.3.2.zip SHA256` を実行し、[同じリリースのチェックサム](https://github.com/marc2825/ViewPrism/releases/download/v0.3.2/viewprism-0.3.2.zip.sha256) と照合します。
- 公開時に確認した SHA-256 は `267bfb52d4385b507d8bde41ce1247634d98bee9d64f103e2b979532de8c6dab` です。ZIP 内の全 20 ファイルがタグの内容と一致し、Blender 5.3.1 でサンプルの書き出しとアンインストールを確認しました。
- [サンプル](../tests/viewprism.blend) と掲載用画像は ZIP に含めず、リポジトリで配布します。README と掲載文のリンクから開けることを確認します。

## 2. 申請前にオーナーが確認すること（約 20 分）

実際のプロジェクトで、Blender 4.5 LTS と 5.3 のどちらか（できれば両方）を使って確認します。
まずサンプルをカメラビューで開き、4 パス・カメラフレーム・ビュー 100% で書き出すと、[掲載画像](images/passes_grid.png) と同じ構図になります。ID の比較には色付きのプレビューを使います。
結果は issue #9 にチェックを付けて記録してください。新しいパネルについての気づきは issue #17 へ。

1. **インストール**: Edit › Preferences › Get Extensions › 右上 ⌄ › **Install from Disk…** で上記 ZIP を入れる。
   - 有効化・無効化・削除がエラーなくできること。
2. **パスの行**: N パネル › ViewPrism の「Passes」で次を確かめる。
   - チェックの切り替えで、行の右のファイル表示（例: PNG 8 + EXR）とエクスポートボタンの「N Passes」が変わること。
   - **歯車**で、そのパスの設定（ファイル形式、深度の範囲など）が開くこと。
3. **書き出し**: 保存済みの .blend で、「Output」の一覧に出たファイル名が、**Export** で実際に `//viewprism/` にできるファイルと一致すること。
   - もう一度押すと、上書きせずに番号が進むこと（既定の Add Number のとき）。
   - Numbering を **Name Only** にして既存の名前にすると、一覧に印が付き、Export が押せなくなる（理由が表示される）こと。
4. **Export As...**: ファイルブラウザで保存できること。キャンセルしても何も書かれないこと。
5. **プレビュー**: 次を確かめる。
   - **目**のボタンで、そのパスがビューポートに大きく表示されること。
   - 左下に 4 パスのサムネイルが並ぶこと。
   - 同じ目をもう一度押すと、大きな表示だけ消えること。
   - 視点を回すと暗くなって「outdated」と出ること。
   - Preview サブパネルの **Auto Refresh** を入れて重めのシーンで視点を回したとき、操作がカクつかず、止まってから更新されること。
6. **日本語**: プリファレンス › インターフェース › 翻訳で日本語にし、次を確かめる。
   - パネル・ツールチップ・メッセージが自然に読めること。
   - 既定のサイドバー幅で文字が切れないこと。
7. **複数ビュー**: 2 つの 3D ビューで角度を変え、各ビューから書き出すと、それぞれの視点になること。
8. **外部アプリでの読み込み**: 普段使うツールで PNG と EXR が開けること。
   - 例: 画像ビューア、Krita/GIMP、Nuke、ComfyUI。
9. **シーンを変えないこと**: Edit › Undo History に ViewPrism の項目がないこと。
   - カメラ・マテリアル・選択・フレームも変わっていないこと。
10. **既定値の保存**: パネルメニューで現在の設定を既定値として保存し、次を確かめる。
   - Blender を再起動しても、その設定で始まること。
   - 別の .blend を開いても、File › New をしても、その設定になること（「UI をロード」をオフにして開いた場合は、直前の設定がそのまま残ります）。
11. **パネルの分かりやすさ**: 分かりにくい表示があればメモする。

問題があれば申請を止めて issue に記録してください。公開後にコードを直した場合はバージョンを上げます。

## 3. 申請手順

画面の文言は変わることがあります。表示に合わせて読み替えてください。

1. https://extensions.blender.org/ に **Blender ID** でログインする（初回は利用規約に同意）。
2. **Upload Extension**（拡張機能のアップロード）を開き、`viewprism-0.3.2.zip` をアップロードする。
   - ZIP 内の `blender_manifest.toml` が検証され、次の項目が自動で入ります: 名前、id `viewprism`、バージョン、タグライン、タグ、ライセンス、権限、Website。
   - id `viewprism` は、アップロードした時点で予約されます。
3. 作成された**ドラフト**の編集画面で、次を登録する。
   - **Description**: `EXTENSION_LISTING.md` の「Description」の Markdown をそのまま貼る。
   - **Icon**（必須）: `branding/viewprism-icon-256.png`
   - **Featured image**（必須）: `branding/viewprism-featured-1920x1080.png`
   - **Previews**（この順を推奨）:
     1. `docs/images/ui_preview_normal.png`
     2. `docs/images/ui_panel.png`
     3. `docs/images/passes_grid.png`
     4. `docs/images/ui_preview_normal_ja.png`
     5. 任意で `docs/images/ui_preview_depth.png`
   - 画像の推奨サイズ・形式はアップロード画面の表示に従ってください。
     - 用意した画像: アイコン 256×256、featured 1920×1080、プレビュー約 16:9、いずれも PNG。
     - 一度アップロードした画像は、プラットフォーム上で再利用できません。
   - Support / Issue tracker の欄があれば `https://github.com/marc2825/ViewPrism/issues` を入れる。
4. プレビュー表示で内容を確認し、**審査に提出**（Submit for review / approval）する。
5. 審査はモデレーターによる手動確認です。コメントは審査キューのページとメールに届きます。
   - よく聞かれる点（権限の理由、通信の有無、スレッド、`ctypes`、`bpy.ops`、ハンドラー）への回答案は `EXTENSION_LISTING.md` の末尾にあります。
   - 修正を求められたら、文章を直すか新しいバージョンの ZIP を上げて再提出します。
6. 承認されると公開され、Blender の Get Extensions からも検索・インストールできるようになります。

### 公開後

- 新しいバージョンは、GitHub でリリースした ZIP を同じ拡張ページの「新しいバージョンをアップロード」から上げます（リリース手順は [開発者ガイド](DEVELOPMENT.md#versions-and-releasing)）。
- 不具合報告は GitHub の issue で受け付けます（リポジトリは公開済み）。

## 4. 未検証の環境

macOS（Metal）、AMD・Intel GPU、Linux の実機 GPU ドライバーは未検証で、掲載文にもそう書いています。全環境の検証は公開の条件にしません（オーナー判断、2026-11-26）。検証済みの環境は [QA レポート](QA_REPORT.md) に、追跡は issue #9 にあります。

## 5. 申請前チェックリスト

- [x] 0.3.2 の CI がすべて成功し、GitHub にリリースした。
- [ ] §2 の確認を終え、issue #9 に記録した。
- [x] `viewprism-0.3.2.zip` の SHA-256 が GitHub リリースの `.sha256` と一致する。
- [ ] 掲載文（`EXTENSION_LISTING.md`）を読み、内容に同意できる。
- [ ] アイコン・featured・プレビュー画像を確認した。
- [ ] 名称 ViewPrism の継続を確認した（`NAMING.md`。正式な商標クリアランスは未実施）。
