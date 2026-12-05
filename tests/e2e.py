"""日記アプリの通しテスト（iPhone 13 相当の画面で実行）

使い方（リポジトリのルートで）:
    pip install playwright && python -m playwright install chromium
    python tests/e2e.py            # 結果を表示、スクリーンショットは tests/shots/ に保存

ローカルサーバーを自動で立ち上げ、仮想の Face ID（WebAuthn 仮想認証器）を使ってテストします。
"""
import base64, datetime as dt, http.server, json, os, socketserver, sys, threading, functools
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tests" / "shots"; SHOTS.mkdir(parents=True, exist_ok=True)
PORT = 8765
PIN = "1234"
def make_png(w=64, h=64):
    import struct, zlib
    raw = b"".join(b"\x00" + bytes(v for x in range(w) for v in ((x * 4) % 256, (y * 4) % 256, 150))
                   for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
PNG = make_png()  # テスト用のグラデーション画像

results = []
def check(name, cond, detail=""):
    results.append((bool(cond), name, detail))
    print(("  OK  " if cond else "  NG  ") + name + (f"  ({detail})" if detail and not cond else ""))

def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    socketserver.TCPServer.allow_reuse_address = True
    s = socketserver.TCPServer(("127.0.0.1", PORT), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

def pin(page, p=PIN):
    for ch in p:
        page.click(f'#keypad [data-k="{ch}"]')
    page.wait_for_timeout(400)

def set_hidden(page, hidden):
    page.evaluate("""h => {
      Object.defineProperty(document, 'hidden', {configurable: true, get: () => h});
      document.dispatchEvent(new Event('visibilitychange'));
    }""", hidden)
    page.wait_for_timeout(300)

def hide_and_show(page):
    set_hidden(page, True); set_hidden(page, False)

def is_locked(page):
    return page.evaluate("document.body.classList.contains('locked')")

def main():
    srv = serve()
    url = f"http://localhost:{PORT}/index.html"
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(**p.devices["iPhone 13"], locale="ja-JP", timezone_id="Asia/Tokyo",
                            accept_downloads=True, service_workers="block")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("dialog", lambda d: d.accept())
        cdp = ctx.new_cdp_session(page)
        cdp.send("WebAuthn.enable")
        cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
            "protocol": "ctap2", "transport": "internal", "hasResidentKey": True,
            "hasUserVerification": True, "isUserVerified": True, "automaticPresenceSimulation": True}})

        print("1. 初回設定")
        page.goto(url); page.wait_for_timeout(500)
        check("初回は暗証番号の設定画面", "暗証番号" in page.inner_text("#lockMsg"))
        pin(page); pin(page)
        check("Face ID の提案が出る", page.is_visible("#pkOfferYes"))
        page.click("#pkOfferYes"); page.wait_for_timeout(800)
        check("ロックが外れて書く画面になる", not is_locked(page))
        page.screenshot(path=str(SHOTS / "01_write_empty.png"), full_page=True)

        print("2. 今日の日記を書く")
        page.fill("#fTitle", "散歩の日")
        page.fill("#fBody", "今日は晴れて気持ちよかった。<b>太字</b>&amp;記号テスト")
        page.fill("#fLearned", "IndexedDB の使い方")
        page.fill("#fNoticed", "朝の光がきれい")
        page.click('#moodPick [data-v="5"]'); page.click('#weatherPick [data-v="sunny"]')
        page.fill("#tagInput", "散歩"); page.press("#tagInput", "Enter")
        page.fill("#tagInput", "#仕事、読書,"); page.wait_for_timeout(100)
        page.set_input_files("#photoInput", files=[{"name": "a.png", "mimeType": "image/png", "buffer": PNG}])
        page.wait_for_timeout(1500)
        check("タグが3つ付く", page.locator("#tagChips .chip").count() == 3, page.inner_text("#tagChips"))
        check("写真が1枚付く", page.locator("#photoGrid img").count() == 1)
        check("保存済み表示", "保存" in page.inner_text("#saveStatus"), page.inner_text("#saveStatus"))
        page.screenshot(path=str(SHOTS / "02_write_filled.png"), full_page=True)

        print("3. 再起動しても残っているか")
        page.reload(); page.wait_for_timeout(1200)
        if is_locked(page): pin(page)
        check("本文と題名が残る", "晴れて" in page.input_value("#fBody") and page.input_value("#fTitle") == "散歩の日")
        check("タグ・写真が残る", page.locator("#tagChips .chip").count() == 3 and page.locator("#photoGrid img").count() == 1)

        print("3b. 写真の保存中に別の日へ移動")
        page.set_input_files("#photoInput", files=[{"name": "b.png", "mimeType": "image/png", "buffer": PNG}])
        page.click("#prevDay"); page.wait_for_timeout(1500)
        page.click("#goToday"); page.wait_for_timeout(800)
        check("移動しても写真が元の日に残る", page.locator("#photoGrid img").count() == 2, str(page.locator("#photoGrid img").count()))

        print("3c. 写真の保存中に別の日へ行き、すぐ戻って書く")
        page.evaluate("""() => { window.__orig = resizeImage; resizeImage = f => new Promise(r => setTimeout(() => window.__orig(f).then(r), 1500)); }""")
        page.set_input_files("#photoInput", files=[{"name": "c.png", "mimeType": "image/png", "buffer": PNG}])
        page.click("#prevDay"); page.wait_for_timeout(200); page.click("#goToday"); page.wait_for_timeout(200)
        page.fill("#fNoticed", "戻ってから書いた文"); page.wait_for_timeout(2500)
        page.evaluate("() => { resizeImage = window.__orig; }")
        page.click("#prevDay"); page.wait_for_timeout(300); page.click("#goToday"); page.wait_for_timeout(800)
        check("戻ってから書いた文が残る", page.input_value("#fNoticed") == "戻ってから書いた文", page.input_value("#fNoticed"))
        check("写真も3枚とも残る", page.locator("#photoGrid img").count() == 3, str(page.locator("#photoGrid img").count()))

        print("4. 前の日も書く")
        page.click("#prevDay"); page.wait_for_timeout(300)
        check("前日は空", page.input_value("#fBody") == "")
        page.fill("#fBody", "昨日の日記。検索用キーワード：コーヒー")
        page.click('#moodPick [data-v="2"]'); page.wait_for_timeout(1000)
        check("「今日の日記へ」が出る", page.is_visible("#goToday"))
        page.click("#goToday"); page.wait_for_timeout(300)

        print("5. カレンダー")
        page.click('#tabs [data-view="v-cal"]'); page.wait_for_timeout(600)
        stats = page.inner_text("#calStats")
        check("カレンダーに件数", "書きました" in stats, stats)
        check("写真のある日は写真表示", page.locator(".cal-cell.ph").count() >= 1)
        page.screenshot(path=str(SHOTS / "03_calendar.png"), full_page=True)

        print("6. さがす")
        page.click('#tabs [data-view="v-search"]'); page.wait_for_timeout(300)
        page.fill("#q", "コーヒー"); page.wait_for_timeout(500)
        check("キーワードで1件", page.locator("#results .res").count() == 1)
        page.fill("#q", "amp"); page.wait_for_timeout(500)
        snip = page.inner_html("#results .res-snip") if page.locator("#results .res").count() else ""
        txt = page.inner_text("#results .res-snip") if page.locator("#results .res").count() else ""
        check("ハイライトでHTMLが壊れない", "<b>太字</b>&amp;記号" in txt and "&lt;" not in txt, txt[:120])
        page.fill("#q", ""); page.click('#tagFilter [data-t="散歩"]'); page.wait_for_timeout(300)
        check("タグで絞り込み", page.locator("#results .res").count() == 1)
        page.click('#tagFilter [data-t="散歩"]'); page.wait_for_timeout(300)
        page.screenshot(path=str(SHOTS / "04_search.png"), full_page=True)

        page.fill("#q", "散歩の"); page.wait_for_timeout(500)
        check("題名でも検索できる", page.locator("#results .res-title mark").count() == 1)
        page.fill("#q", "晴 晴れて"); page.wait_for_timeout(500)
        check("長い語を優先して色付け", "<mark>晴れて</mark>" in page.inner_html("#results .res-snip"))
        page.fill("#q", ""); page.wait_for_timeout(300)

        print("6b. AI分析（DeepSeekは偽の応答に差し替え）")
        ds = {"content": "### 気分の流れ\n- よい日が続いています", "finish": "stop", "calls": 0, "sent": ""}
        def ds_route(route):
            ds["calls"] += 1; ds["sent"] = route.request.post_data or ""
            route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"},
                          body=json.dumps({"choices": [{"message": {"role": "assistant", "content": ds["content"], "reasoning_content": "…"}, "finish_reason": ds["finish"]}]}))
        page.route("https://api.deepseek.com/**", ds_route)
        page.click('#tabs [data-view="v-ai"]'); page.wait_for_timeout(500)
        check("キー未登録なら案内が出る", "APIキー" in page.inner_text("#aiNote"))
        page.evaluate("setMeta('dsKey', 'sk-test')")
        ds["content"], ds["finish"] = "", "length"
        page.click('#tabs [data-view="v-settings"]'); page.wait_for_timeout(400)
        page.click("#dsTest"); page.wait_for_timeout(800)
        check("思考だけで上限に達しても接続テストは成功", "接続できました" in page.inner_text("#toast"), page.inner_text("#toast"))
        page.click('#tabs [data-view="v-ai"]'); page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "06_ai.png"), full_page=True)
        page.click("#aiRun"); page.wait_for_selector("#sheetOk", state="visible"); page.click("#sheetOk"); page.wait_for_timeout(800)
        check("分析で上限に達したら専用の案内", "上限" in page.inner_text("#aiResult"), page.inner_text("#aiResult"))
        ds["content"], ds["finish"] = "### 気分の流れ\n- よい日が続いています", "stop"
        page.click("#aiRun"); page.wait_for_selector("#sheetOk", state="visible"); page.click("#sheetOk"); page.wait_for_timeout(800)
        check("分析結果が表示され履歴に残る", "よい日が続いています" in page.inner_text("#aiResult") and page.locator("#aiHistory details").count() == 1)
        check("写真はDeepSeekに送らない", "data:image" not in ds["sent"] and "晴れて" in ds["sent"])

        print("7. 書き出し")
        page.click('#tabs [data-view="v-settings"]'); page.wait_for_timeout(500)
        page.screenshot(path=str(SHOTS / "05_settings.png"), full_page=True)
        page.click("#exportBtn"); page.wait_for_selector("#sheetOk", state="visible")
        with page.expect_download() as dl:
            page.click("#sheetOk")
        path = dl.value.path(); data = json.loads(Path(path).read_text())
        check("書き出しに2日分", len(data["entries"]) == 2)
        check("書き出しに写真", len(data["photos"]) == 3)

        print("8. 読み込み（変な値を含むバックアップ）")
        bad = json.loads(json.dumps(data))
        bad["entries"].append({"date": "2020-01-01", "body": "古い日記", "mood": 9, "weather": "x", "tags": "notarray"})
        bad["photos"].append({"id": 'x" onerror="window.__xss=1', "date": "2020-01-01", "data": "data:image/png;base64," + base64.b64encode(PNG).decode()})
        bad["entries"].append({"date": "2020-01-02", "body": "写真つき", "photoIds": ['x" onerror="window.__xss=1']})
        page.set_input_files("#importInput", files=[{"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(bad).encode()}])
        page.wait_for_timeout(1500)
        page.click('#tabs [data-view="v-search"]'); page.wait_for_timeout(500)
        check("変な気分の値でも検索画面が落ちない", page.locator("#results .res").count() >= 3, f"{page.locator('#results .res').count()}件")
        page.evaluate("openDate('2020-01-02')"); page.click('#tabs [data-view="v-write"]'); page.wait_for_timeout(800)
        check("写真IDからHTMLが注入されない", page.locator("[onerror]").count() == 0)
        try:
            page.evaluate("calY=2020; calM=0; renderCal()"); page.wait_for_timeout(300); ok = True
        except Exception as e:
            ok = False; errors.pop() if errors else None
        check("変な気分の値でもカレンダーが落ちない", ok)
        try:
            page.evaluate("aiDays = 3650; renderAI()"); page.wait_for_timeout(300)
            page.evaluate("(async () => entriesToText(periodEntries(await allEntries(), 3650)))()"); ok = True
        except Exception:
            ok = False
        check("変な気分の値でもAI分析の集計・送信文が作れる", ok)

        print("9. ロック")
        page.click('#tabs [data-view="v-write"]')
        set_hidden(page, True)
        check("アプリを離れるとロック", is_locked(page))
        page.evaluate("passkeyId_saved = passkeyId; passkeyId = null")  # 自動Face IDを止めて暗証番号を試す
        set_hidden(page, False)
        for i in range(5): pin(page, "0000")
        check("5回間違えると待ち時間", "秒" in page.inner_text("#lockMsg"), page.inner_text("#lockMsg"))
        page.evaluate("localStorage.removeItem('lockUntil'); localStorage.removeItem('failCount')")
        page.evaluate("passkeyId = passkeyId_saved; document.querySelector('#pkUnlock').classList.remove('invisible')")
        page.click("#pkUnlock"); page.wait_for_timeout(800)
        check("Face ID（仮想）で解除", not is_locked(page))

        print("10. 日付をまたいだとき")
        ctx2 = b.new_context(**p.devices["iPhone 13"], locale="ja-JP", timezone_id="Asia/Tokyo", service_workers="block")
        pg = ctx2.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.clock.install(time=dt.datetime(2026, 12, 5, 23, 58, tzinfo=dt.timezone(dt.timedelta(hours=9))))
        pg.goto(url); pg.wait_for_timeout(500)
        pin(pg); pin(pg)
        if pg.is_visible("#pkOfferNo"): pg.click("#pkOfferNo")
        pg.wait_for_timeout(300)
        check("23:58は12月5日", "12月5日" in pg.inner_text("#dateTitle"))
        hide_and_show(pg)
        pg.clock.fast_forward("08:00:00")
        hide_and_show(pg)
        pin(pg); pg.wait_for_timeout(500)
        title = pg.inner_text("#dateTitle")
        check("翌朝開くと今日（12月6日）になっている", "12月6日" in title, title)
        ctx2.close()

        check("JSエラーなし", not errors, " / ".join(errors)[:300])
        b.close()
    srv.shutdown()
    ng = [r for r in results if not r[0]]
    print(f"\n結果: {len(results) - len(ng)}/{len(results)} 合格")
    sys.exit(1 if ng else 0)

if __name__ == "__main__":
    main()
