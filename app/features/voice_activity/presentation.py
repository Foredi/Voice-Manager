from __future__ import annotations

import io
from datetime import datetime, timedelta
from pathlib import Path

import discord
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.core.config import VOICE_TIMEZONE

def format_duration(seconds: int) -> str:
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes = remainder // 60
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m"


def add_interval_to_hourly(hourly: list[int], started: float, ended: float) -> None:
    cursor = started
    while cursor < ended:
        local_time = datetime.fromtimestamp(cursor, VOICE_TIMEZONE)
        next_hour = local_time.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        boundary = next_hour.timestamp()
        if boundary <= cursor:
            boundary = cursor + 3600
        segment_end = min(ended, boundary)
        hourly[local_time.hour] += max(0, int(segment_end - cursor))
        cursor = segment_end


def _font(size: int, bold: bool = False):
    bundled = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    bundled_font = bundled / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    try:
        return ImageFont.truetype(str(bundled_font), size)
    except OSError:
        pass

    names = (
        ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "Arial.ttf", "Helvetica.ttc"]
        if bold else
        ["DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "Helvetica.ttc"]
    )
    candidates = []
    for name in names:
        candidates.extend((
            f"/usr/share/fonts/truetype/dejavu/{name}",
            f"/usr/share/fonts/truetype/liberation2/{name}",
            f"/usr/share/fonts/truetype/liberation/{name}",
            f"/Library/Fonts/{name}",
            f"/System/Library/Fonts/Supplemental/{name}",
        ))
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    # Pillow's old bitmap fallback is tiny regardless of requested size.
    # Newer Pillow versions support a scalable built-in fallback.
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _fit_text(draw: ImageDraw.ImageDraw, value: str, max_width: int, size: int, *, bold=False) -> str:
    original = str(value)
    value = original
    font = _font(size, bold)
    while value and draw.textbbox((0, 0), value + "…", font=font)[2] > max_width:
        value = value[:-1]
    return value + ("…" if value != original else "")


def render_voice_dashboard(member: discord.Member, periods: dict[int, int], rooms: list[dict],
                           hourly: list[int], session_counts: list[int], total_seconds: int,
                           companions: list[dict],
                           avatar_bytes: bytes | None = None) -> io.BytesIO:
    """Render a polished Discord profile card from this bot's voice activity data."""
    width, height = 1600, 1000
    bg, panel, dark = "#100b24", "#21163f", "#17102f"
    text, muted = "#f7f1ff", "#c4b4e9"
    purple, pink, blue, cyan, green = "#a855f7", "#e879a9", "#4a9cff", "#35d9d0", "#43d17a"
    image = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(image)
    regular, medium, bold, title_font = _font(20), _font(22), _font(27, True), _font(38, True)

    def rounded(box, radius=22, fill=panel, outline=None, line_width=1):
        draw.rounded_rectangle(box, radius, fill=fill, outline=outline, width=line_width)

    def label(x, y, value, font=medium, fill=text, anchor=None):
        draw.text((x, y), str(value), font=font, fill=fill, anchor=anchor)

    # Header and avatar.
    rounded((28, 26, 1572, 205), 30, "#181034", "#483078", 2)
    if avatar_bytes:
        try:
            avatar = Image.open(io.BytesIO(avatar_bytes)).convert("RGB")
            avatar = ImageOps.fit(avatar, (132, 132))
            mask = Image.new("L", (132, 132), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 131, 131), fill=255)
            image.paste(avatar, (72, 48), mask)
            draw.ellipse((69, 45, 207, 183), outline=purple, width=4)
        except (OSError, ValueError):
            pass
    label(235, 62, _fit_text(draw, member.display_name, 410, 43, bold=True), title_font)
    label(238, 120, _fit_text(draw, f"@{member.name}  ·  Voice profile", 410, 22), medium, muted)
    created = member.created_at.strftime("%b %d, %Y").replace(" 0", " ")
    joined = member.joined_at.strftime("%b %d, %Y").replace(" 0", " ") if member.joined_at else "Unknown"
    for x, heading, value, accent in ((690, "ACCOUNT CREATED", created, purple), (1010, "JOINED SERVER", joined, blue)):
        rounded((x, 58, x + 285, 150), 20, "#241946", "#392663", 1)
        draw.rounded_rectangle((x, 58, x + 8, 150), 4, fill=accent)
        label(x + 24, 76, heading, _font(15, True), muted)
        label(x + 24, 106, value, medium, text)

    # Activity overview cards.
    rounded((28, 225, 1572, 410), 28, panel, "#392663", 1)
    label(58, 245, "VOICE ACTIVITY OVERVIEW", bold)
    metrics = [
        ("1d", periods.get(1, 0) / 3600, "TOTAL · 24H", purple),
        ("7d", periods.get(7, 0) / 3600, "TOTAL · 7 DAYS", blue),
        ("30d", sum(hourly) / 3600, "TOTAL · 30 DAYS", cyan),
        ("∞", total_seconds / 3600, "LIFETIME TOTAL", pink),
    ]
    for i, (period, hours, caption, accent) in enumerate(metrics):
        x = 58 + i * 375
        rounded((x, 295, x + 350, 382), 19, dark)
        draw.rounded_rectangle((x, 295, x + 9, 382), 4, fill=accent)
        label(x + 27, 306, period, _font(30, True), accent)
        label(x + 105, 311, f"{hours:.2f}h", _font(28, True), text)
        label(x + 105, 348, caption, _font(14, True), muted)

    # Top voice rooms, filtering stale channel IDs from deleted rooms.
    rounded((28, 430, 780, 685), 26, panel, "#392663", 1)
    label(58, 448, "TOP VOICE CHANNELS · 30 DAYS", bold)
    valid_rooms = [(member.guild.get_channel(int(row["channel_id"])), row) for row in rooms]
    valid_rooms = [(channel, row) for channel, row in valid_rooms if channel is not None]
    for i, (channel, row) in enumerate(valid_rooms[:3]):
        y = 500 + i * 56
        rounded((55, y, 752, y + 45), 13, dark)
        label(76, y + 10, str(i + 1), _font(19, True), (purple, blue, cyan)[i])
        label(125, y + 10, _fit_text(draw, channel.name, 380, 19), regular)
        label(720, y + 10, format_duration(int(row["total_seconds"])), _font(17, True), muted, "ra")
    if not valid_rooms:
        label(64, 520, "No voice channel data", regular, muted)

    # Companion leaderboard.
    rounded((805, 430, 1572, 685), 26, panel, "#392663", 1)
    label(835, 448, "VOICE COMPANIONS · ALL TIME", bold)
    max_seconds = max((int(row["total_seconds"]) for row in companions[:3]), default=0)
    for i, row in enumerate(companions[:3]):
        y = 500 + i * 56
        rounded((832, y, 1545, y + 45), 13, dark)
        label(851, y + 10, str(i + 1), _font(19, True), (purple, blue, cyan)[i])
        other = member.guild.get_member(int(row["user_id"]))
        name = other.display_name if other else row.get("member_name") or "Former member"
        label(900, y + 10, _fit_text(draw, name, 300, 18), regular)
        bar_left, bar_right = 1225, 1440
        rounded((bar_left, y + 16, bar_right, y + 29), 7, "#302251")
        fraction = int((bar_right - bar_left) * int(row["total_seconds"]) / max_seconds) if max_seconds else 0
        if fraction:
            rounded((bar_left, y + 16, bar_left + fraction, y + 29), 7, (purple, blue, cyan)[i])
        label(1524, y + 10, format_duration(int(row["total_seconds"])), _font(15, True), muted, "ra")
    if not companions:
        label(842, 520, "No companion data", regular, muted)

    # Hourly activity chart.
    rounded((28, 710, 1572, 955), 26, panel, "#392663", 1)
    label(58, 730, "VOICE ACTIVITY BY HOUR", bold)
    chart_left, chart_top, chart_width, chart_height = 88, 788, 1450, 125
    for grid in range(1, 4):
        gy = chart_top + chart_height - int(chart_height * grid / 4)
        draw.line((chart_left, gy, chart_left + chart_width, gy), fill="#49366c", width=1)
    peak = max(hourly, default=0)
    slot = chart_width / 24
    colors = [purple if h < 8 else blue if h < 16 else cyan for h in range(24)]
    for hour, seconds in enumerate(hourly[:24]):
        bar_h = int((seconds / peak) * chart_height) if peak else 0
        x0 = int(chart_left + hour * slot + 10)
        x1 = int(chart_left + (hour + 1) * slot - 10)
        if bar_h:
            rounded((x0, chart_top + chart_height - bar_h, x1, chart_top + chart_height), 8, colors[hour])
        if hour % 2 == 0:
            label((x0 + x1) // 2, 922, f"{hour:02}:00", _font(13), muted, "mm")

    timezone_name = getattr(VOICE_TIMEZONE, "key", "UTC")
    label(38, 970, f"Server lookback: Last 30 days  ·  Timezone: {timezone_name}", _font(14), muted)
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output
