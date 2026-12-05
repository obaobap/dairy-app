# 日記アプリ（自分専用・iPhone向けPWA）

## 構成
- `index.html` に HTML/CSS/JS がすべて入った1ファイル構成。ビルド不要。
- データは iPhone の IndexedDB（`diary-db`：entries / photos / meta）だけに保存。外部送信なし。
- `sw.js` はオフライン用。**アプリを更新したら `CACHE` の番号を必ず1つ上げる。**
- GitHub Pages（main ブランチ / root）で公開。main にマージ＝本番反映。

## 守ること
- 日記データを失う変更は絶対に避ける。IndexedDB のストア名・キー、バックアップJSONの形式（`app:'diary', version:1`）を変えるときは、古いデータ・古いバックアップを読めるようにする。
- 外部ライブラリ・外部通信は追加しない（CDN読み込みも不可）。
- 文言はやさしい日本語。ユーザーは専門用語に詳しくない前提。
- innerHTML に入れる値は必ず `esc()` を通す。

## 作業の流れ（通常のアプリ開発フロー）
1. 変更したら `python tests/e2e.py` を実行し、全項目合格を確認する。
2. 新しい機能や修正には、tests/e2e.py にテストを1つ以上追加する。
3. 大きめの変更は `code-reviewer` エージェントでレビュー、画面の変更は `ux-reviewer` で確認する。
4. ブランチを切ってPRにする。main への直接pushはしない。

## エージェント（.claude/agents/）
- `qa-tester`：E2Eテストを実行・追加し、失敗の原因を報告する
- `code-reviewer`：データ消失・iOS特有の不具合・セキュリティを中心にレビュー（編集しない）
- `ux-reviewer`：スクリーンショットを見て、毎日の使い勝手をレビュー（編集しない）
