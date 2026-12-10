"""用 CDP 驱动无头 Chrome 走完跟读页面流程并截图（A–I）。

前置：先启动服务  .venv/Scripts/python.exe -m uvicorn app.main:app --port 8005
运行：.venv/Scripts/python.exe tools/browser_shots.py
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
import websocket

BASE = Path(__file__).resolve().parent.parent
SHOTS = BASE / "screenshots"
FIX = BASE / "samples" / "fixtures"
SHOTS.mkdir(exist_ok=True)

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9227
PROFILE = BASE / ".cdp-profile"
URL = "http://127.0.0.1:8005/"


class CDP:
    def __init__(self, port: int = PORT):
        for _ in range(60):
            try:
                data = httpx.get(f"http://127.0.0.1:{port}/json/list", timeout=2).json()
                pages = [t for t in data if t.get("type") == "page"]
                if pages:
                    self.ws = websocket.create_connection(pages[0]["webSocketDebuggerUrl"], timeout=60)
                    self._id = 0
                    for m in ("Page.enable", "Runtime.enable", "DOM.enable"):
                        self.send(m)
                    return
            except Exception:
                time.sleep(0.5)
        raise SystemExit("无法连接 Chrome 调试端口")

    def send(self, method: str, **params):
        self._id += 1
        self.ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self._id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def goto(self, url: str, wait: float = 2.5):
        self.send("Page.navigate", url=url)
        time.sleep(wait)

    def js(self, expr: str):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    def wait_for(self, expr: str, timeout: float = 90.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.js(expr):
                return True
            time.sleep(0.5)
        return False

    def set_file(self, selector: str, path: Path):
        root = self.send("DOM.getDocument", depth=-1)["root"]["nodeId"]
        node = self.send("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        if not node:
            raise RuntimeError(f"找不到元素 {selector}")
        self.send("DOM.setFileInputFiles", files=[str(path)], nodeId=node)
        # 手动派发 change，headless 下 setFileInputFiles 不保证触发
        self.js(f"document.querySelector('{selector}').dispatchEvent(new Event('change', {{bubbles:true}}))")

    def shot(self, name: str, width: int = 1280):
        metrics = self.send("Page.getLayoutMetrics")
        css = metrics.get("cssContentSize") or metrics.get("contentSize")
        height = max(int(css["height"]) + 24, 900)
        self.send("Emulation.setDeviceMetricsOverride", width=width, height=height,
                  deviceScaleFactor=1, mobile=False)
        res = self.send("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                        clip={"x": 0, "y": 0, "width": width, "height": height, "scale": 1})
        out = SHOTS / f"{name}.png"
        out.write_bytes(base64.b64decode(res["data"]))
        self.send("Emulation.clearDeviceMetricsOverride")
        print(f"  [{name}] {out.name}  {width}x{height}")
        return out


def launch():
    subprocess.Popen(
        [CHROME, "--headless=new", f"--remote-debugging-port={PORT}",
         f"--user-data-dir={PROFILE}", "--window-size=1280,1000",
         "--no-first-run", "--no-default-browser-check",
         "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
         "--autoplay-policy=no-user-gesture-required", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def main() -> int:
    launch()
    c = CDP()
    c.goto(URL, 3.0)

    # A. 初始页面：真实声音列表已加载
    c.wait_for("document.querySelectorAll('#voiceSel option').length > 10", 60)
    count = c.js("document.querySelectorAll('#voiceSel option').length")
    print(f"  声音下拉项：{count}")
    c.shot("A-页面加载-真实声音列表")

    # B. 点击播放：真实调用 TTS，audio 元素拿到 src
    c.js("document.getElementById('playBtn').click()")
    ok = c.wait_for("(document.getElementById('player').src||'').includes('/api/tts/audio/')", 60)
    print("  TTS 播放:", ok)
    time.sleep(1.5)
    c.shot("B-TTS真实合成-可播放音频")

    # C. 标准录音：上传 → ASR 文本 + 评分
    c.set_file("#audioFile", FIX / "A_clear.wav")
    time.sleep(0.4)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.getElementById('sOverall').textContent !== '—'", 120)
    time.sleep(1.0)
    print("  C 总分:", c.js("document.getElementById('sOverall').textContent"),
          "识别:", c.js("document.getElementById('asrText').textContent"))
    c.shot("C-标准录音-识别与评分")

    # D. 故意读错 three→tree：应标红并给音素提示
    c.js("document.getElementById('resetBtn').click()")
    c.set_file("#audioFile", FIX / "A_wrong_three_tree.wav")
    time.sleep(0.3)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.querySelectorAll('#words .w.bad').length > 0", 120)
    time.sleep(1.0)
    print("  D 标红词:", c.js("[...document.querySelectorAll('#words .w.bad')].map(e=>e.textContent.trim()).join(',')"))
    c.shot("D-故意读错-three变tree-定位到单词并给纠音提示")

    # E. 故意读错 thin→sink
    c.js("document.getElementById('resetBtn').click()")
    c.set_file("#audioFile", FIX / "A_wrong_thin_sink.wav")
    time.sleep(0.3)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.querySelectorAll('#hints .hint').length > 0", 120)
    time.sleep(1.0)
    c.shot("E-故意读错-thin变sink-疑似音素提示")

    # F. 漏读 swim
    c.js("document.getElementById('resetBtn').click()")
    c.set_file("#audioFile", FIX / "A_missing_swim.wav")
    time.sleep(0.3)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.querySelectorAll('#words .w.missing').length > 0", 120)
    time.sleep(1.0)
    c.shot("F-漏读-swim未识别-完整度下降")

    # G. 噪声录音：可靠性降级 + 封顶
    c.js("document.getElementById('resetBtn').click()")
    c.set_file("#audioFile", FIX / "A_noisy_snr8.wav")
    time.sleep(0.3)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.getElementById('confMeta').textContent.includes('质量')", 120)
    time.sleep(1.0)
    c.shot("G-背景噪声-可靠性降级并封顶")

    # H. 非法文件：错误提示明确
    c.js("document.getElementById('resetBtn').click()")
    bad = SHOTS / "not-audio.txt"
    bad.write_text("this is definitely not an audio file", encoding="utf-8")
    c.set_file("#audioFile", bad)
    time.sleep(0.3)
    c.js("document.getElementById('submitBtn').click()")
    c.wait_for("document.getElementById('reqStatus').className.includes('err')", 60)
    time.sleep(0.8)
    print("  H 错误提示:", c.js("document.getElementById('reqStatus').textContent"))
    c.shot("H-格式错误-明确报错不伪装成功")

    # I. 切换英音 + 慢速再播放
    c.js("document.getElementById('resetBtn').click()")
    c.js("document.getElementById('sentenceSel').selectedIndex = 4;"
         "document.getElementById('sentenceSel').dispatchEvent(new Event('change'));"
         "document.getElementById('voiceSel').value='en-GB-SoniaNeural';"
         "document.getElementById('rateSel').value='slow';"
         "document.getElementById('playBtn').click()")
    c.wait_for("document.getElementById('ttsMeta').textContent.includes('en-GB')", 60)
    time.sleep(1.5)
    print("  I meta:", c.js("document.getElementById('ttsMeta').textContent"))
    c.shot("I-切换英音慢速-参数可配置")

    bad.unlink(missing_ok=True)
    print("\n截图完成，位于", SHOTS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
