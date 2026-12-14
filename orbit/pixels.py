"""Optional offscreen RGB observation using the legacy pygame renderer."""

from pathlib import Path

import pygame as pg

from .view import H, View, W, X, Y


class Pixels:
    def __init__(self, size=256, *, chart_path=None):
        self.path = Path(chart_path) if chart_path is not None else None
        if not pg.font.get_init():
            pg.font.init()
        self.size = size
        self.view = View()
        self.surface = pg.Surface((W, H))
        self.field = self.surface.subsurface((X - 344, Y - 344, 688, 688))
        self.rgb = pg.Surface((size, size))

    def capture(self, env):
        if self.view.chart is not env.chart:
            self.view.bind(env.chart, self.path)
        self.view.draw(self.surface, env, "训练", "暂停")
        pg.transform.smoothscale(self.field, (self.size, self.size), self.rgb)
        return pg.image.tobytes(self.rgb, "RGB")
