"""Look shared by every Ursina screen: palette, fonts, labels, buttons."""

from pathlib import Path

import ursina as u
from panda3d.core import FontPool, SamplerState, get_model_path

from shaders import GLYPH_SHADER

ASSETS = Path(__file__).resolve().parent / 'assets'
MAP_BACKGROUND = ASSETS / 'map-background.png'
BOARD_WIDTH = 1.54
PANEL = '#203237'
INK = '#152526'
PAPER = '#f5f1df'
ROUTE = '#3f514d'
ACTIVE_ROUTE = '#f4cd72'


class Theme:
    """Build the labels, buttons and backdrop that share one look."""

    @staticmethod
    def text(**options: object) -> u.Text:
        """Render a label using the font's antialiased coverage."""
        return u.Text(shader=GLYPH_SHADER, **options)

    @staticmethod
    def button(**options: object) -> u.Button:
        """Draw button captions with the glyph rendering of other labels."""
        button = u.Button(**options)
        button.text_entity.shader = GLYPH_SHADER
        return button

    @staticmethod
    def background(foreground: u.Entity) -> None:
        """Fill the viewport with the artwork, keep the foreground legible."""
        u.application.fonts_folder = ASSETS / 'fonts'
        u.Text.default_font = 'DejaVuSansMono-Bold.ttf'
        u.Text.default_resolution = 64
        font_folder = str(u.application.fonts_folder)
        model_path = get_model_path()
        directories = model_path.get_directories()
        if all(str(path) != font_folder for path in directories):
            model_path.append_directory(font_folder)
        font = FontPool.load_font(u.Text.default_font)
        font.set_texture_margin(8)
        font.set_minfilter(SamplerState.FT_linear_mipmap_linear)
        GLYPH_SHADER.compile()
        u.window.color = u.color.hex('#295879')
        texture = u.Texture(MAP_BACKGROUND, filtering='bilinear')
        image_aspect = texture.width / texture.height
        background = u.Entity(parent=u.camera.ui, model='quad', z=5,
                              name='map-background', texture=texture)
        aspect = 0.0

        def resize() -> None:
            """Reframe both layers when the window changes aspect ratio."""
            nonlocal aspect
            new_aspect = u.window.aspect_ratio
            if new_aspect == aspect:
                return
            aspect = new_aspect
            u.camera.ui_lens.set_film_size(20 * aspect, 20)
            background.scale = (aspect, 1, 1)
            width = min(1.0, aspect / image_aspect)
            height = min(1.0, image_aspect / aspect)
            background.texture_scale = (width, height)
            background.texture_offset = ((1 - width) / 2, (1 - height) / 2)
            foreground.scale = min(1.0, aspect / BOARD_WIDTH)

        background.update = resize
        resize()
