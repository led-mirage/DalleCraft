# <img src="assets/app.ico" width="48"> DalleCraft

[![GitHub All Releases](https://img.shields.io/github/downloads/led-mirage/DalleCraft/total?color=blue)](https://github.com/led-mirage/DalleCraft/releases)
[![GitHub release](https://img.shields.io/github/v/release/led-mirage/DalleCraft)](https://github.com/led-mirage/DalleCraft/releases)
[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Copyright (c) 2025-2026 led-mirage

## 💎 概要

DalleCraft（ダリ・クラフト）は、GPT Image 2.5 / 2.6を利用した画像生成アプリケーションです。

OpenAI API、Microsoft Foundryに対応しています。GPT Image 2.5 / 2.6のFlareとSunburstを切り替えて利用できます。

手早く開始したい方は、[クイックスタートガイド](QuickStart.md)をご参照ください。

<div class="page"/>

## 💎 スクリーンショット

<img src="doc/screenshot_2.8.0.png" width="550"><br>
<img src="doc/screenshot_2.5.0_settings.png" width="550"><br>

### 🖼️ 作例

<div class="page"/>
<img src="doc/generated_image_2.8.0.png" width="550"><br>
※ 解像度：1920 x 1280、品質：Max

## 💎 特徴

このアプリはAIを使って手軽に高画質な画像を作りたい人、高性能なPCを持っていない人にとって便利なツールです。

### 主な機能

- テキストプロンプトからGPT Image 2.5 / 2.6による画像を生成
- GPT Image 2.5 / 2.6のFlareとSunburstを切り替えて利用可能
- GPT Image 2.6の生成前の計画量（Low、Medium、High）を設定可能
- GPT Image 2.6によるアニメーションGIF生成に対応（フレーム数・間隔・画質を指定可能）
- OpenAI APIとMicrosoft Foundryに対応
- `Ctrl+V`またはドラッグ＆ドロップで参照画像を最大2枚添付した画像生成に対応
- 添付直後の1枚目の参照画像に、ブラシで編集範囲を指定して生成可能
- メイン画面から解像度と画質を変更できるクイック設定
- 静止画とアニメーションGIFをメイン画面から切り替え可能
- 生成画像の右クリックメニューから画像をクリップボードへコピー
- セッションログの添付画像を右クリックして、コピー・保存・入力画像として再利用・画像情報の確認
- 生成画像の右上にある星ボタンでお気に入りを登録・解除
- ヘッダーのフィルターボタンで、お気に入りを起点に画像を絞り込んで表示
- 生成画像に任意の画像名を設定し、個別保存時の初期ファイル名として利用
- セッション内のすべての画像、またはお気に入り画像だけを任意のフォルダーへ一括保存
- 生成画像の右クリックメニューから、その画像を参照元にした編集を開始
- 生成画像をブラシで塗り、編集範囲を指定した画像編集に対応
- 元のプロンプトと参照画像を使った画像の再作成
- 拡大表示した画像をマウス操作でズーム・移動
- 生成画像の拡大表示で、左右端のボタンまたはキーボードの左右キーを使って前後の画像へ循環移動
- 生成画像と入力画像をセッションごとに保存し、過去の履歴を閲覧可能

### メリット

- 高画質な画像を手軽に生成できます。
- 高性能なPCは必要ありません。
- セッションごとに画像が保存されるので、画像の管理がしやすいです。
- 過去のセッションの画像の閲覧が可能です。

### デメリット

- APIの利用料金が発生します。※本アプリ自体は無料です。

<div class="page"/>

## 💎 事前準備

### APIキーの取得

### 📌 OpenAIを使用する場合

- [OpenAI PlatformのAPIキー管理画面](https://platform.openai.com/api-keys)でAPIキーを作成してください。

### 📌 Microsoft Foundryを使用する場合

- Microsoft Foundryリソースを作成し、APIキーとOpenAI v1推論エンドポイントを取得してください。
- 利用するGPT Image 2.5 / 2.6モデルをデプロイしてください。複数のモデルを切り替える場合は、それぞれのデプロイが必要です。
- デプロイ可能なリージョンは[Microsoftの公式サイト](https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure-region-availability)でご確認ください。

<div class="page"/>

## 💎 インストール

### 📌 実行ファイル（DalleCraft.exe）を使う場合

1. このツールを配置するディレクトリを作成します。
2. [Releasesページ](https://github.com/led-mirage/DalleCraft/releases)からZIPファイルをダウンロードして、作成したディレクトリに解凍します。

### 📌 Pythonで実行する場合

1. プロジェクト用ディレクトリを作成し、移動します。
2. GitHubからソースを取得します：
    ```
    git clone https://github.com/led-mirage/DalleCraft.git
    ```
3. 仮想環境を作成し、アクティベートします（推奨）：
    ```
    python -m venv .venv
    .\.venv\scripts\activate
    ```
4. 必要なライブラリをインストールします：
    ```
    pip install -r requirements.txt
    ```

## 💎 設定

### 📌 OpenAIを使用する場合

- OSの環境変数にOPENAI_API_KEYを追加し、APIキーを設定してください。
- 使用する環境変数名はアプリの設定画面から変更できます。

### 📌 Microsoft Foundryを使用する場合

- OSの環境変数にAZURE_OPENAI_API_KEYを追加し、APIキーを設定してください。
- OSの環境変数にAZURE_OPENAI_ENDPOINTを追加し、Foundryのデプロイ画面に表示されるOpenAI v1推論エンドポイントを設定してください。
- 使用する環境変数名はアプリの設定画面から変更できます。
- アプリの設定画面で、利用するモデルに対応するデプロイ名を設定してください。未使用モデルのデプロイ名は空欄にできます。

### 📌 画像サイズのプリセット

メイン画面と設定画面に表示する画像サイズは、`config.json`の`model.size_presets`で変更できます。`auto`または`WIDTHxHEIGHT`形式で指定してください。重複やGPT Imageの制約に合わない値は読み込み時に除外されます。

幅と高さは16の倍数、アスペクト比は1:3から3:1、各辺は3840px以下、総画素数は655,360から8,294,400の範囲で指定する必要があります。設定を変更した場合はDalleCraftを再起動してください。

アニメーションGIFはGPT Image 2.6でのみ利用できます。GIF生成時の解像度は`auto`に固定され、フレーム数は2～16、フレーム間隔は20～2000msの範囲で10ms単位に指定できます。PNG、JPEG、WebPの静止参照画像は利用できますが、マスクによる範囲指定編集と生成済みGIFの再編集には対応していません。

<div class="page"/>

## 💎 実行方法

📌 実行ファイル（DalleCraft.exe）を使う場合

DalleCraft.exeをダブルクリックして起動します。

📌 Pythonで実行する場合

以下のコマンドを実行します。
```
python src/main.py
```

## 💎 GPT Image APIの利用料金

GPT Image API利用料金は[OpenAIの公式サイト](https://developers.openai.com/api/docs/pricing)でご確認ください。Microsoft Foundryを利用する場合は、[Microsoftの公式サイト](https://azure.microsoft.com/en-us/pricing/details/microsoft-foundry/)でご確認ください。

入力・画像出力トークン等に応じて課金され、モデル、画像サイズ、品質によって料金が異なります。

画像生成後、画像を右クリックして「画像情報を表示」を選ぶと、APIレスポンスに含まれる入力・出力・合計トークン数と概算料金を確認できます。概算料金は生成時点の単価とともにセッションへ保存されます。メイン画面には現在表示中のセッションの積算料金も控えめに表示され、マウスを重ねると正確な値と集計件数を確認できます。

概算料金の単価は、`config.json`とは別の`pricing.json`で管理します。`tokens_per_price_unit`は各単価が何トークン当たりかを表し、初期値は100万トークンです。`providers`以下へAPIタイプ、モデル名、テキスト入力・画像入力・画像出力の単価を設定してください。変更はDalleCraftの再起動後に反映されます。

Microsoft Foundryには、Global Standardの公開料金を基にした概算単価を`"*"`で初期設定しています。契約やリージョン等によって実際の料金が異なる場合は、デプロイ名ごとの設定を追加するか、`"*"`の値を変更してください。

```json
"foundry": {
    "*": {
        "text_input": 5.0,
        "image_input": 8.0,
        "image_output": 30.0
    }
}
```

表示される料金は`pricing.json`の値を使った概算であり、実際の請求額を保証するものではありません。APIからトークン情報が返らなかった場合や、利用中のモデルに単価が設定されていない場合は算出されません。

参照画像を添付した場合、その画像は選択中のOpenAI APIまたはMicrosoft Foundryのエンドポイントへ送信され、入力画像にも料金が発生します。参照画像は最大2枚まで添付でき、各画像を20MB未満に制限しています。長辺が2048pxを超える場合は送信前に自動縮小します。

添付した画像はセッション履歴から再表示できるように、縮小後の画像をローカルの`logs/input-images`フォルダへ保存します。生成画像は`images`フォルダ、セッション情報は`logs`フォルダへ保存します。

## 💎 注意事項

### ウィルス対策ソフトの誤認問題

このプログラムの実行ファイル（DalleCraft.exe）はウィルス対策ソフトにマルウェアと誤認されることがあります。

もちろん、このアプリに悪意のあるプログラムは入っていませんが、気になる人は上記の「Pythonで実行する場合」で実行してください。

誤認問題が解決できるのが一番いいのですが、いい方法が見つかっていないので申し訳ありませんがご了承ください。

VirusTotalでのチェック結果は[ここ](https://www.virustotal.com/gui/file/012407c4c1794841869b52d14d0ca850cdc8a9aa980ef98d92264e0c65700f6e/detection)で確認できます（2026/12/27 v2.15.0）

70個中2個のアンチウィルスエンジンで検出

<div class="page"/>

## 💎 使用しているライブラリ

### 🔖 pywebview 5.4
ホームページ： https://github.com/r0x0r/pywebview  
ライセンス：  BSD-3-Clause license  

### 🔖 openai 3.74.1
ホームページ： https://github.com/openai/openai-python  
ライセンス： Apache License 2.0  

### 🔖 pillow 13.0.0
ホームページ： https://github.com/python-pillow/Pillow  
ライセンス： MIT-CMU License  

### 🔖 Font Awesome Free 6.7.2
ホームページ：https://fontawesome.com/  
ライセンス：Icons: CC BY 4.0, Fonts: SIL OFL 1.1, Code: MIT License

## 💎 使用しているライブラリ（ビルド時）

### 🔖 PyInstaller 6.22.3
ホームページ： https://github.com/pyinstaller/pyinstaller  
ライセンス： GPL 2.0 License / Apache License 2.0  

### 🔖 pyinstaller-versionfile 3.1.0
ホームページ： https://github.com/DudeNr33/pyinstaller-versionfile<br>
ライセンス： MIT License

### 🔖 PyYAML 6.0.3
ホームページ： https://github.com/yaml/pyyaml<br>
ライセンス： MIT License

## 💎 ライセンス

© 2025-2026 led-mirage

本アプリケーションは MITライセンス の下で公開しています。詳細については、プロジェクトに含まれる LICENSE ファイルをご参照ください。

<div class="page"/>

## 💎 バージョン履歴

### 2.15.0 (2026/12/27)

- セッション一覧を追加し、サムネイルで過去の作業を確認してカードから該当のセッションを開けるように変更
- 一覧からセッション名を直接編集できるように変更
- 一覧の2列表示（各カード最大5枚）と3列表示（最大3枚）を切り替え、最後に選んだ列数を保存
- 一覧をスクロールすると次のセッションを自動で読み込み、サムネイルは表示に合わせて読み込んでキャッシュ
- 開発・ビルド環境をPython 3.14.11に更新し、仮想環境のフォルダ名を`.venv`に統一

### 2.14.0 (2026/12/20)

- GPT Image 2.6によるアニメーションGIF生成に対応
- openaiライブラリのバージョンを3.74.1に更新
- Pythonからの実行時もウィンドウ左上にアプリアイコンを表示するように変更

### 2.13.0 (2026/12/18)

- 添付直後の1枚目の参照画像に、ブラシで編集範囲を指定して生成できるように変更

### 2.12.0 (2026/12/13)

- 生成画像の拡大表示に、左右端のナビゲーションボタンとキーボードの左右キーによる循環式の前後移動を追加

### 2.11.0 (2026/12/01)

- お気に入り表示モードを追加し、選択時のお気に入りとモード中に生成した画像だけを表示できるように変更
- セッションログの添付画像に、コピー・保存・再利用・画像情報を確認できる右クリックメニューを追加

### 2.10.1 (2026/11/22)

- 設定画面から戻った際に、入力途中のプロンプトが失われる問題を修正

### 2.10.0 (2026/11/15)

- GPT Image 2.6 Flare、GPT Image 2.6 Sunburstに対応
- GPT Image 2.6の生成前の計画量設定に対応
- 生成時に使用した計画量を画像情報で確認できるように変更
- GPT Image 2.6の概算料金表示に対応
- GPT Image 2.5を互換モデルとして引き続き選択可能
- Microsoft Foundryのデプロイ名をモデルごとに設定できるように変更
- 既存のバージョン3.0設定をバージョン4.0へ自動移行
- 生成画像の右クリックメニューを用途別に整理し、区切り線を追加

### 2.9.0 (2026/11/10)

- 生成画像をブラシで塗り、編集範囲を指定した画像編集に対応
- 編集範囲のブラシサイズ変更、右ドラッグでの消去、ズーム、移動、一括クリアに対応
- 決定済みの編集範囲を再表示して編集できるように対応

### 2.8.0 (2026/11/09)

- セッション内のすべての画像、またはお気に入り画像だけを任意のフォルダーへ一括保存できるように変更

### 2.7.0 (2026/11/08)

- 生成画像のお気に入り登録・解除に対応
- 生成画像への画像名の設定に対応
- openaiライブラリのバージョンを3.46.0に更新

### 2.6.0 (2026/11/07)

- 生成画像の右クリックメニューから、その画像を参照元にした編集を開始できるように変更
- 生成画像を削除しても、セッションの概算料金から発生済み料金を減算しないように修正

### 2.5.0 (2026/11/07)

- 画像生成に使用したトークン数を画像情報に表示
- `pricing.json`の単価を使った概算料金の表示に対応
- セッションごとの積算料金をメイン画面へ表示

### 2.4.0 (2026/11/07)

- GPT Image 2.5の解像度プリセットを追加
- 解像度プリセットを`config.json`から変更できるように改善

### 2.3.0 (2026/11/05)

- 参照画像を最大2枚まで添付できるように変更

### 2.2.0 (2026/11/04)

- 生成画像をクリップボードへコピーする右クリックメニューを追加
- 拡大表示した画像のズームとドラッグ移動に対応
- 画像の再作成時に元の参照画像も再送信するように変更

### 2.1.0 (2026/11/03)

- 解像度と画質をメイン画面から変更できるクイック設定を追加
- `Ctrl+V`またはドラッグ＆ドロップによる入力画像の添付に対応
- 参照画像を添付した画像生成と、セッション履歴への入力画像の保存・表示に対応
- 入力画像に20MBの容量制限と、長辺2048pxを上限とする自動縮小処理を追加
- メイン画面に現在使用中のAPI種別を表示

### 2.0.0 (2026/11/03)

- GPT Image 2.5 Flare、GPT Image 2.5 Sunburstに対応
- Microsoft FoundryのOpenAI v1エンドポイントに対応
- DALL-E 2、DALL-E 3、GPT Image 1の生成サポートを終了
- 画像サイズの自動選択と`xhigh`、`max`画質に対応
- Pythonのバージョンを3.14.10に更新
- openaiライブラリのバージョンを3.42.1に更新
- Pillowライブラリのバージョンを13.0.0に更新
- PyInstallerのバージョンを6.22.3に更新

### 1.2.0 (2025/11/30)

- Fix: GPT Image 1モデルのパラメータ取得部分に問題があったため修正
- GPT Image 1モデルの動作確認を完了
- openaiライブラリのバージョンを2.8.1に更新
- pillowライブラリをバージョン12.0.0に更新

### 1.1.1 (2025/06/08)

- Hotfix: Azure OpenAI Serviceでの画像生成ができないバグを修正

### 1.1.0 (2025/06/08)

- GPT Image 1モデルに対応
- openaiライブラリのバージョンを1.84.0に更新
- PyInstallerのバージョンを6.14.0に更新

### 1.0.1 (2025/05/17)

- リファクタリングのみ（機能の追加、変更はありません）
    - Applicationクラスのスリム化
    - Serviceクラスの導入

### 1.0.0 (2025/03/30)

- ファーストバージョン
