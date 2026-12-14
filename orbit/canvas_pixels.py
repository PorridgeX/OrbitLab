"""Optional offscreen OrbitChart frames from an existing Python Env."""

import base64
from contextlib import ExitStack

from .engine import Env
from .player import DEFAULT, JudgeFeed, Session, payload

# Read only the playfield, excluding DOM controls and the result sidebar.
_CAPTURE = """({packet,size,flow,touch,brightness})=>{
    accept(packet,true);
    time=packet.t;
    if(!window.observation){
        window.observation=document.createElement("canvas");
        observation.width=observation.height=size;
        observation.getContext("2d",{willReadFrequently:true});
    }
    View.render(observation,chart,time,flow,1,touch,{
        viewport:{width:size,height:size},hands:plan,jacket:image,brightness,rotateStars:true
    });
    const ctx=observation.getContext("2d");
    ctx.save();
    ctx.setTransform(1,0,0,1,0,0);
    ctx.globalCompositeOperation="destination-over";
    ctx.fillStyle="#101721";
    ctx.fillRect(0,0,size,size);
    ctx.restore();
    const rgba=ctx.getImageData(0,0,size,size).data;
    const rgb=new Uint8Array(size*size*3);
    for(let i=0,k=0;i<rgba.length;i+=4){
        rgb[k++]=rgba[i];rgb[k++]=rgba[i+1];rgb[k++]=rgba[i+2];
    }
    const parts=[];
    for(let k=0;k<rgb.length;k+=8192)parts.push(String.fromCharCode(...rgb.subarray(k,k+8192)));
    return btoa(parts.join(""));
}"""


class CanvasPixels:
    """Open one headless Edge page per chart and reuse it for every frame."""

    def __init__(self, size=256, *, chart_path=None, flow=8, touch=7.5, brightness=15):
        if not isinstance(size, int) or not 32 <= size <= 2048:
            raise ValueError("size must be between 32 and 2048")
        self.options = {"size": size, "flow": flow, "touch": touch, "brightness": brightness}
        self.path = chart_path
        self.stack = ExitStack()
        self.chart = None
        self.results = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.stack.close()
        self.chart = self.results = None

    def bind(self, env):
        from playwright.sync_api import sync_playwright

        from canvas_player import LocalPlayer

        self.close()
        session = Session(self.path or DEFAULT, env.chart.difficulty if self.path else None)
        session.data.update(payload(env))
        session.data["audio"] = False
        session.env = Env(env.chart, record=False)
        with ExitStack() as stack:
            server = stack.enter_context(LocalPlayer(session))
            pw = stack.enter_context(sync_playwright())
            browser = pw.chromium.launch(channel="msedge", headless=True)
            stack.callback(browser.close)
            page = browser.new_page()
            page.goto(server.url)
            page.locator("#stageState").filter(has_text="待播放").wait_for(
                state="attached", timeout=8000
            )
            self.stack = stack.pop_all()
            self.page = page
            self.chart = env.chart

    def capture(self, env):
        if env.chart is not self.chart:
            self.bind(env)
        reset = env.results is not self.results
        if reset:
            self.feed = JudgeFeed()
            self.results = env.results
            self.last = 0
        packet = self.feed.packet(env, env.results[self.last :])
        if reset:
            packet.update(reset=True, mode="manual")
        frame = self.page.evaluate(_CAPTURE, dict(packet=packet, **self.options))
        self.last = len(env.results)
        return base64.b64decode(frame)
