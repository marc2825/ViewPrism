<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="branding/viewprism-wordmark-dark.png">
    <img alt="ViewPrism - Viewport Pass Exporter" src="branding/viewprism-wordmark-light.png" width="560">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/marc2825/ViewPrism/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/marc2825/ViewPrism/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/marc2825/ViewPrism/releases"><img alt="Release" src="https://img.shields.io/github/v/release/marc2825/ViewPrism?include_prereleases&amp;sort=semver&amp;label=release"></a>
  <img alt="Blender 4.5 LTS – 5.3" src="https://img.shields.io/badge/Blender-4.5%20LTS%20%E2%80%93%205.3-e87d0d">
  <a href="LICENSE"><img alt="License: GPL-3.0-or-later" src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue"></a>
  <img alt="Platforms tested" src="https://img.shields.io/badge/tested-Windows%20%7C%20Linux-4c78dd">
</p>

# ViewPrism — Viewport Pass Exporter

[English](README.md)

いま見ている3Dビューポートから、画素単位で揃った **Depth / Normal / Object ID / Mask** をワンクリックで書き出す Blender アドオンです。カメラもコンポジタもレンダー設定も不要で、シーンは一切変更しません。

![1つのビューポートから書き出した深度・法線・オブジェクトID（表示用の色）・マスク](docs/images/passes_grid.png)

**[ティザーと同じサンプルシーンをダウンロード](tests/viewprism.blend)**（Blender 4.5 LTS、1.3 MB）。GitHub では「Download raw file」を押してください。

カメラビューで開きます。別の視点で開いた場合はテンキーの 0 で切り替えます。ViewPrism で **4 パスすべて** をオンにし、**カメラフレーム** を有効にして、サイズを **ビュー 100%** にすると、上と同じ構図で 640 × 360 px の画像を書き出せます。

上段は左から深度（手前が白）とカメラ空間の法線、下段はオブジェクト ID とマスクです。ID はプレビューで色分けし、ファイルには整数で保存します。ID の単位を「オブジェクト」から「インスタンス」に変えると、手前の 5 つの小球にそれぞれ別の ID が付きます。

> **プレリリース**（Blender 4.5 以上）。ViewPrism 0.3.2 を Windows 11・NVIDIA で、Blender 4.5.17（OpenGL）と 5.3.1（Vulkan・OpenGL）を使って検証しました。
> 過去の CI 結果は [QA レポート](docs/QA_REPORT.md)、実操作と他のハードウェアでの確認状況は [#9](https://github.com/marc2825/ViewPrism/issues/9) を参照してください。

## 特長

Blender 標準のパスは正確ですが、カメラ、ビューレイヤーのパス、コンポジタまたは出力設定、レンダリングが必要で、その変更はファイルに残ります。ViewPrism は現在のビューの評価済みジオメトリを GPU で描画し、データパスを直接書き出します。

- **現在の視点から、カメラ不要。** 透視・平行投影・カメラビューに対応。カメラビューではレンダーと同じカメラ枠をそのまま書き出します。
- **シーンを変更しない。** オブジェクト、カメラ、マテリアル、ノード、パス、レンダー設定を作成・変更せず、アンドゥ履歴も増やしません。設定は .blend に保存されません。
- **パス間の整合性。** 深度・法線・ID・マスクは同じ描画の同じフラグメントから得るため、構造的に一致します（`マスク == 深度が有限 == ID > 0`）。
- **データとして使える値。** シーン単位の平面深度（float EXR）、符号付きカメラ空間法線、どのレンダーエンジンでも使える整数オブジェクトID、行列とID対応表を含む JSON。

## インストール

1. [Releases](https://github.com/marc2825/ViewPrism/releases) から `viewprism-<version>.zip` をダウンロード（プレリリースはその旨を表示。`.sha256` ファイルも添付）。ソースからビルドする場合:
   `python tools/build_extension.py --blender "<path>/blender.exe"` → `dist/viewprism-<version>.zip`
2. Blender ›「編集」›「プリファレンス」›「エクステンションを入手」› ⌄ ›「ディスクからインストール…」でZIPを選択。
3. 3Dビューポート › サイドバー（N）› **ViewPrism** タブ。

## 使い方

![ViewPrism のサイドバー（日本語表示）、ノーマルのプレビューと 4 パスのサムネイル](docs/images/ui_preview_normal_ja.png)

1. **パス**: 書き出すもの（**深度・ノーマル・オブジェクトID・マスク**）にチェックを入れます。
   - 各行には書き出すファイル（例: `PNG 8 + EXR`）が表示されます。
   - **目**のボタンで、そのパスをビューポートに重ねて表示します（表示のみ。もう一度押すと隠れます）。
   - **歯車**のボタンで、そのパスの設定をまとめて開きます（ファイル形式とビット数、深度の範囲と色、ノーマルの軸、ID の単位）。
2. **サイズ**: **ビュー**（ビューポートの大きさ × 倍率。カメラビューではレンダー解像度）または **カスタム**（ビューの縦横比で幅を指定、またはロックを外して幅 × 高さで中央を切り出し）。カメラのボタンで、カメラビューのときにカメラフレームをそのまま書き出すかを選べます。
3. **出力**: フォルダー（既定は保存済み .blend の隣の `//viewprism/`）、名前、番号の付け方を指定します。
   - その下の枠に、**エクスポートで書き出されるファイルがそのまま一覧表示**されます。
   - 同名のファイルが既にあると印が付きます。その間は、「番号を付ける」・上書き・名前の変更のいずれかをするまでエクスポートできません。
4. **「N パスをエクスポート」** で書き出します。**「名前を付けてエクスポート…」** ではフォルダーと名前を指定できます（視点はファイルブラウザを開いた時点で確定）。

プレビュー中は、同じキャプチャから作った **4 パスのサムネイル** がビューポートの左下に並びます。

- 視点やシーンが変わると、プレビューは暗く表示され、古くなったことを示します。
- 「更新」を押すか、「プレビュー」サブパネルの **自動更新** をオンにしてください。自動更新は、視点が止まってから取り直します。1 回のプレビューに 3 秒より長くかかるシーンでは、自動的にオフになります。

パネルは英語と日本語に対応しており、Blender のインターフェース言語に従います（日本語は「プリファレンス › インターフェース › 翻訳」）。

## 出力

| ファイル | 内容 | 形式 |
|---|---|---|
| `<name>_depth.exr` | 平面深度: 視線方向の距離（ビュー空間の −Z）、シーン単位 | float32 `Z`（背景は NaN）+ `A` マスク |
| `<name>_depth.png` | 表示用深度: near〜far で線形（Auto = 見えている最も近い面〜最も遠い面、または Fixed） | 8/16bit グレー。既定は手前が白、背景は遠方色（変更可） |
| `<name>_normal.png` | カメラ空間法線: +X 右、+Y 上、+Z 手前 | RGB = n × 0.5 + 0.5、8/16bit、X/Y 反転オプション、背景は黒または (0.5, 0.5, 1) |
| `<name>_normal.exr` | 符号付き法線 | float32 `R G B` + `A` マスク |
| `<name>_id.png` | オブジェクトID（0 = 背景） | 16bit グレー、画素値 = ID（最大 65 535） |
| `<name>_id.exr` | オブジェクトID | 32bit 符号なし整数チャンネル `id` |
| `<name>_mask.png` | 前景マスク | 8bit、255 = 前景 |
| `<name>_meta.json` | ビュー/投影行列、解像度、フレーム、深度範囲と向き、ID→オブジェクト名、警告、処理時間 | JSON（絶対パスは含めません） |

規約: 画素は上の行から、各画素中心で1サンプル（アンチエイリアスなし）、色管理なし。IDはキャプチャごとにオブジェクト名順で割り当て（既定は元オブジェクト単位。インスタンサー単位・インスタンス単位も選択可）。

**メタデータとプライバシー。** 既定では JSON にオブジェクト名（ID対応表の目的そのもの）と、カメラビューではカメラ名が含まれます。「出力の詳細 › 名前: 匿名化」にすると、名前の代わりに中立的なラベル（`object_1` など）を書き、警告からも名前を除きます。ID・画像・カメラ行列は変わりません。エラー情報にファイルシステムのパスは含めません。ただし、画像そのもの、指定したファイル名、カメラの位置関係からシーンの内容が分かる可能性は残ります。

**安全な書き込み。** 上書きは「名前のみ」で選択できます。自動連番では複数の Blender から同時に書き出せるよう、空き番号を予約します。macOS や Linux でハードリンクを使えないドライブに保存するときは、出力名で空のファイルを確保し、書き出しの直前に再確認します。処理中は他のアプリでこのファイルを置き換えないでください。

自由視点の平行投影では、すべての深度が正になるよう深度の原点を手前のクリップ面へ移動します（メタデータに記録）。カメラビューではレンダーの Depth パスと同じくカメラからの距離です。同じカメラの Cycles と比較した誤差は、深度の相対誤差 p99 が 4e-6、法線が 0.02° でした。

## 制限事項

- ジオメトリのみ: シェーダーのディスプレイスメント、バンプ/ノーマルマップ、アルファ透過、ボリューム、ヘア/カーブ、ポイントクラウド、グリースペンシルは反映されません。ディスプレイスメント、透過、ビューポートとレンダーでモディファイア設定が異なるオブジェクトは警告し、未対応の可視オブジェクトは一覧表示します。
- ワイヤー/バウンディング表示のオブジェクトは除外。ビューポートのクリッピング領域（Alt+B）は適用されません。
- カメラフレームは透視投影と平行投影に対応しています。パノラマとカスタム投影は未対応です。
- 大きな画像で空きメモリが少ない場合や、GPU で画像全体の描画領域を確保できない場合は、解像度を維持して分割描画を試みます。処理時間は長くなり、完成したパスを保持するメモリは必要です。分割した場合はメタデータに記録されます。
- エッジはエイリアスあり（1画素1サンプル。Cycles のデータパスと同様）。
- アニメーション（連番）出力は未対応。
- 1辺最大 16 384 px、1枚最大 3,350万画素。IDのPNGは最大 65 535（それ以上は EXR）。
- 処理時間はシーン、GPU ドライバー、空きメモリで変わります。キャプチャとファイル書き出しの[測定結果とテスト条件](docs/PERFORMANCE.md)を公開しています。

## 他の方法との比較

カメラとコンポジタを既に用意しているなら、Blender 標準のパスが基準です（シェーディング効果も反映されます）。AI向けアドオンの多くはカメラとコンポジタでレンダリングし、コンポジタ設定を書き換えたり消したりするものもあります。ViewPrism が優れていない点も含めた比較は [docs/COMPETITORS.md](docs/COMPETITORS.md) を参照してください。

## 開発

```
# 純粋テスト（Blender UI 不要。Blender 同梱の NumPy 入り Python を使用）
"<blender dir>/5.3/python/bin/python.exe" -m unittest discover -s tests/pure
# 全検証: 独立ハーネス、GPUバックエンド別GUIスイート、ビルド、パッケージ導入/削除（--bench で性能比較）
python tools/run_all_checks.py --blender "<path>/blender.exe"
```

CI（GitHub Actions）では次を実行します。

- lint と Windows/Linux での純粋テスト
- 全履歴を対象にしたシークレット・プライバシースキャン
- Linux 上の Blender 4.5 LTS・5.0・5.1・5.2・5.3 による全検証（Xvfb + Mesa ソフトウェア OpenGL）
- Windows 上の 4.5 LTS・5.3 によるバックグラウンド検証

`vX.Y.Z` タグを push すると、検証済みZIPとその SHA-256 を GitHub リリースとして公開します（1.0 未満はプレリリース）。

- `viewprism/` — アドオン本体（`projection`、`encode`、`png`、`exr`、`export`、`writer` は `bpy` を使いません）。UI もテストも同じ入口 `viewprism.capture.capture(context, request)` を通ります。
- `viewpass-dev/` — 独立検証ハーネスと仕様書（変更していません）。
- 設計: [docs/decisions/0001-renderer.md](docs/decisions/0001-renderer.md) · 状況: [docs/STATUS.md](docs/STATUS.md) · テスト: [docs/TEST_MATRIX.md](docs/TEST_MATRIX.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

## ライセンス

**GNU General Public License バージョン3、またはそれ以降の任意のバージョン**（`GPL-3.0-or-later`）で提供します。詳細は [LICENSE](LICENSE) を参照してください。Copyright © 2026 marc2825.

サンプルシーン、`branding/` のロゴ、 `docs/images/` の画像にも同じライセンスが適用されます。ただし、ViewPrism の名称やロゴを他の製品の商標として使う権利は含みません。
