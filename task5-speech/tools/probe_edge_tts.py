"""探测 edge-tts：免密钥可用性、声音数量、语速控制、输出文件是否可播放。"""
import asyncio, os, time, json

import edge_tts

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
TEXT = "The red ball is on the table."


async def list_voices():
    voices = await edge_tts.list_voices()
    en = [v for v in voices if v["Locale"].startswith("en-")]
    print(f"总声音 {len(voices)} 个，英文 {len(en)} 个")
    for loc in ("en-US", "en-GB"):
        names = sorted(v["ShortName"] for v in en if v["Locale"] == loc)
        print(f"  {loc}: {len(names)} -> {names[:6]}")
    return en


async def synth(name, rate, tag):
    t0 = time.time()
    comm = edge_tts.Communicate(TEXT, name, rate=rate)
    path = os.path.join(OUT, f"{tag}.mp3")
    await comm.save(path)
    size = os.path.getsize(path)
    print(f"  {tag}: voice={name} rate={rate} bytes={size} 用时={time.time()-t0:.1f}s")
    return size


async def main():
    await list_voices()
    sizes = []
    sizes.append(await synth("en-US-AriaNeural", "+0%", "normal_us"))
    sizes.append(await synth("en-US-AriaNeural", "-35%", "slow_us"))
    sizes.append(await synth("en-GB-RyanNeural", "+0%", "normal_gb"))
    print("结果:", "全部有声" if all(s > 5000 for s in sizes) else "存在空文件")


asyncio.run(main())
