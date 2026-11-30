import argparse
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from quzimu.media import probe


def video_ready(page):
    video = page.locator("#preview-video")
    for _ in range(80):
        if video.evaluate("(node) => node.videoWidth === 320 && node.readyState >= 1"):
            return
        time.sleep(.1)
    raise AssertionError("Preview did not decode the expected video.")


def drag_region(page, first, last):
    plane = page.locator("#region-plane")
    box = plane.bounding_box()
    assert box, "The region plane is not visible."
    page.mouse.move(box["x"] + box["width"] * first[0], box["y"] + box["height"] * first[1])
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] * last[0], box["y"] + box["height"] * last[1], steps=10)
    page.mouse.up()


def touch_region(page):
    box = page.locator("#region-plane").bounding_box()
    assert box
    session = page.context.new_cdp_session(page)
    try:
        for index in range(9):
            fraction = index / 8
            point = {"x": box["x"] + box["width"] * (.40 + .20 * fraction),
                     "y": box["y"] + box["height"] * (.77 + .07 * fraction)}
            session.send("Input.dispatchTouchEvent", {
                "type": "touchStart" if index == 0 else "touchMove", "touchPoints": [point]})
        session.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    finally:
        session.detach()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8766/")
    parser.add_argument("--fixture", default=".runtime/quality-v2/hard-subtitles.mp4", type=Path)
    parser.add_argument("--out", default=".runtime/browser", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        desktop = browser.new_context(viewport={"width": 1440, "height": 960}, accept_downloads=True)
        page = desktop.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.url)
        expect(page.get_by_text("CUDA 可用")).to_be_visible(timeout=20000)
        page.locator("#source-url").fill("https://example.com/not-tiktok")
        page.get_by_role("button", name="加入下载队列").click()
        expect(page.get_by_text("请输入有效的 TikTok 单条视频链接或短链接。")).to_be_visible()
        page.locator("#import-file").set_input_files(args.fixture.resolve())
        expect(page.get_by_text("已导入本地视频。")).to_be_visible()
        page.get_by_role("button", name="去除字幕", exact=True).click()
        video_ready(page)
        expect(page.locator("#region-box")).to_be_visible()
        page.get_by_role("button", name="播放", exact=True).click()
        page.get_by_role("button", name="暂停", exact=True).click()
        page.get_by_role("button", name="框选", exact=True).click()
        drag_region(page, (.40, .77), (.60, .84))
        first = page.locator("[data-part=w]").input_value()
        page.get_by_role("button", name="添加选区").click()
        drag_region(page, (.14, .18), (.47, .27))
        expect(page.locator("#region-plane .region-box")).to_have_count(2)
        page.get_by_role("button", name="选区 1", exact=True).click()
        expect(page.locator("[data-part=w]")).to_have_value(first)
        page.get_by_role("button", name="选区 2", exact=True).click()
        page.get_by_role("button", name="删除选区", exact=True).click()
        expect(page.locator("#region-plane .region-box")).to_have_count(1)
        page.get_by_role("button", name="添加选区").press("Enter")
        expect(page.get_by_role("button", name="选区 2", exact=True)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("[data-part=x]")).to_be_focused()
        page.get_by_role("button", name="删除选区", exact=True).click()
        page.get_by_role("button", name="添加选区").click()
        drag_region(page, (.14, .18), (.47, .27))
        page.screenshot(path=args.out / "desktop-region.png")
        with page.expect_response(lambda response: response.request.method == "POST"
                                  and response.url.endswith("/repair")) as queued:
            page.get_by_role("button", name="加入去字幕队列").click()
        assert queued.value.status == 202
        seeds = queued.value.json()["options"]["regions"]
        assert len(seeds) == 2 and abs(seeds[0]["w"] - .20) < .02 and abs(seeds[1]["y"] - .18) < .02, seeds
        expect(page.get_by_role("dialog")).not_to_be_visible()
        clean = page.locator("#repair-list .job")
        expect(clean.get_by_text("已完成")).to_be_visible(timeout=90000)
        clean.get_by_role("button", name="预览").click()
        video_ready(page)
        page.get_by_role("button", name="关闭").click()
        with page.expect_download() as downloaded:
            clean.get_by_role("link", name="下载").click()
        result = args.out / "browser-clean.mp4"
        downloaded.value.save_as(result)
        info = probe(result)
        assert info["audio"] and info["duration"] == 2.0, info
        assert not errors, errors
        page.screenshot(path=args.out / "desktop.png")
        print("Desktop: rejected invalid URL; imported, previewed, queued, repaired on CUDA and downloaded.", info)
        desktop.close()

        mobile = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page = mobile.new_page()
        page.goto(args.url)
        expect(page.get_by_text("暂无下载或导入记录")).to_be_visible()
        for width in (320, 390):
            page.set_viewport_size({"width": width, "height": 844})
            size = page.locator("html").evaluate("(node) => [node.scrollWidth, window.innerWidth]")
            assert size == [width, width], size
        page.locator("#import-file").set_input_files(args.fixture.resolve())
        page.get_by_role("button", name="去除字幕", exact=True).tap()
        video_ready(page)
        dialog = page.get_by_role("dialog")
        assert dialog.evaluate("(node) => node.getBoundingClientRect().right <= innerWidth")
        expect(dialog.get_by_role("button", name="加入去字幕队列")).to_be_visible()
        page.get_by_role("button", name="添加选区").tap()
        touch_region(page)
        expect(page.locator("#region-plane .region-box")).to_have_count(2)
        assert dialog.get_by_role("button", name="加入去字幕队列").evaluate("""node => {
            const bounds = node.getBoundingClientRect();
            const dialog = node.closest("dialog").getBoundingClientRect();
            return bounds.bottom <= dialog.bottom && bounds.bottom <= innerHeight;
        }"""), "The mobile job button is clipped by the dialog."
        page.screenshot(path=args.out / "mobile-region.png")
        dialog.get_by_role("button", name="关闭").tap()
        expect(dialog).not_to_be_visible()
        print("Mobile: isolated session, 320/390px layout, second region and first tap after drawing verified.")
        browser.close()


if __name__ == "__main__":
    main()
