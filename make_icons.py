#!/usr/bin/env python3
"""生成 PWA 应用图标"""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

OUT = Path(__file__).resolve().parent / 'icons'
OUT.mkdir(exist_ok=True)

# 找一个中文字体
FONT_CANDIDATES = [
    r'C:\Windows\Fonts\simsun.ttc',
    r'C:\Windows\Fonts\msyh.ttc',
    r'C:\Windows\Fonts\simhei.ttf',
    r'C:\Windows\Fonts\STSONG.TTF',
]
font_path = None
for p in FONT_CANDIDATES:
    if Path(p).exists():
        font_path = p
        break


def make_icon(size, path):
    img = Image.new('RGB', (size, size), (44, 44, 44))  # 深灰底
    draw = ImageDraw.Draw(img)

    # 柔和渐变感：画一个稍亮的圆
    margin = int(size * 0.06)
    draw.ellipse([margin, margin, size - margin, size - margin],
                 fill=(58, 54, 50))

    # 文字
    char = '秋'
    font_size = int(size * 0.55)
    if font_path:
        try:
            font = ImageFont.truetype(font_path, font_size)
        except Exception:
            font = ImageFont.load_default()
    else:
        font = ImageFont.load_default()

    # 居中测量
    bbox = draw.textbbox((0, 0), char, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (size - tw) / 2 - bbox[0]
    y = (size - th) / 2 - bbox[1]

    draw.text((x, y), char, font=font, fill=(248, 246, 243))
    img.save(path, 'PNG')
    print(f'  ✓ {path.name} ({size}x{size})')


make_icon(192, OUT / 'icon-192.png')
make_icon(512, OUT / 'icon-512.png')
make_icon(180, OUT / 'apple-touch-icon.png')
print('完成')
