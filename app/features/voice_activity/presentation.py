from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import discord
from PIL import Image, ImageDraw, ImageFont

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


def build_voice_activity_embed(
    member: discord.Member,
    total_seconds: int,
    periods: dict[int, int],
    rooms: list[dict],
    current_room_seconds: int,
    companions: list[dict],
) -> discord.Embed:
    embed = discord.Embed(
        title="Voice Activity",
        description=f"Thống kê thời gian thoại của **{member.display_name}**",
        color=discord.Color.from_rgb(47, 49, 54),
    )
    embed.set_thumbnail(url=member.display_avatar.url)
    activity_lines = [f"**{days} ngày**　{seconds / 3600:.2f} giờ" for days, seconds in periods.items()]
    embed.add_field(name="Voice Activity", value="\n".join(activity_lines), inline=False)
    room_lines = []
    current_channel_id = member.voice.channel.id if member.voice and member.voice.channel else None
    current_room_seen = False
    visible_rooms = []
    for item in rooms:
        channel = member.guild.get_channel(item["channel_id"])
        # Old voice sessions can outlive their channel. Don't expose deleted rooms.
        if channel is None:
            continue
        visible_rooms.append((channel, item))
    for channel, item in visible_rooms[:5]:
        is_current = item["channel_id"] == current_channel_id
        current_room_seen = current_room_seen or is_current
        marker = "🔊 " if is_current else ""
        room_lines.append(f"{marker}{name} · **{format_duration(item['total_seconds'])}**")
    if member.voice and member.voice.channel and not current_room_seen:
        current = member.voice.channel
        room_lines.insert(0, f"🔊 {current.mention} · **{format_duration(current_room_seconds)}** (phiên hiện tại)")
    embed.add_field(name="Room bạn thường vào • 30 ngày", value="\n".join(room_lines) or "Chưa có dữ liệu room.", inline=False)

    companion_lines = []
    for rank, item in enumerate(companions[:5], 1):
        other = member.guild.get_member(item["user_id"])
        display = other.mention if other else f"{discord.utils.escape_markdown(item.get('member_name') or 'Former member')} (`{item['user_id']}`)"
        companion_lines.append(f"**{rank}.** {display} · **{format_duration(item['total_seconds'])}** cùng voice")
    embed.add_field(name="Người bạn đã treo voice cùng · tất cả thời gian", value="\n".join(companion_lines) or "Chưa có dữ liệu người cùng phòng.", inline=False)
    embed.add_field(name="Tổng tích lũy", value=f"**{format_duration(total_seconds)}**", inline=True)
    if member.voice and member.voice.channel:
        voice_location = f"Đang ở {member.voice.channel.mention} · {format_duration(current_room_seconds)} trong phiên này"
    else:
        voice_location = "Hiện không ở voice"
    embed.add_field(name="Trạng thái hiện tại", value=voice_location, inline=True)
    embed.set_footer(text="Biểu đồ hoạt động theo giờ trong 30 ngày gần nhất")
    return embed


def render_voice_chart(hourly: list[int], session_counts: list[int]) -> io.BytesIO:
    matplotlib_cache = Path(tempfile.gettempdir()) / "permanent-voicemaster-matplotlib"
    matplotlib_cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_cache))
    os.environ.setdefault("XDG_CACHE_HOME", str(matplotlib_cache))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    figure, axis = plt.subplots(figsize=(12, 4.2))
    figure.patch.set_facecolor("#2b2d31")
    axis.set_facecolor("#2b2d31")
    axis.tick_params(colors="#c9cdd2", labelsize=10)
    for spine in axis.spines.values():
        spine.set_visible(False)
    axis.grid(axis="x", color="#41434a", alpha=0.28, linewidth=0.7)
    axis.set_axisbelow(True)

    hours = np.arange(24)
    smooth_hours = np.linspace(0, 23, 300)
    voice_minutes = np.asarray(hourly, dtype=float) / 60
    starts = np.asarray(session_counts, dtype=float)
    voice_curve = np.interp(smooth_hours, hours, voice_minutes)
    start_curve = np.interp(smooth_hours, hours, starts)
    voice_peak = max(float(voice_curve.max()), 1e-9)
    start_peak = max(float(start_curve.max()), 1e-9)
    voice_curve = voice_curve / voice_peak * 100
    start_curve = start_curve / start_peak * 100
    kernel_x = np.arange(-9, 10)
    kernel = np.exp(-(kernel_x ** 2) / (2 * 2.8 ** 2))
    kernel /= kernel.sum()
    voice_curve = np.convolve(np.pad(voice_curve, (9, 9), mode="edge"), kernel, mode="valid")
    start_curve = np.convolve(np.pad(start_curve, (9, 9), mode="edge"), kernel, mode="valid")

    voice_color, start_color = "#df4f91", "#39b85a"
    axis.plot(smooth_hours, voice_curve, color=voice_color, linewidth=3.3, label="Voice · phút", solid_capstyle="round")
    axis.fill_between(smooth_hours, voice_curve, color=voice_color, alpha=0.07)
    axis.set_xlabel("Giờ trong ngày", color="#c9cdd2", labelpad=10)
    axis.set_xticks(range(0, 24, 2), [f"{hour:02}:00" for hour in range(0, 24, 2)])
    axis.set_xlim(0, 23)
    axis.set_ylim(0, 108)
    axis.set_yticks([])
    axis.plot(smooth_hours, start_curve, color=start_color, linewidth=3.0, label="Lượt vào voice", solid_capstyle="round")
    axis.legend(loc="upper right", frameon=False, ncol=2, labelcolor="#f2f3f5")
    axis.set_title(f"Voice Activity · 30 ngày ({VOICE_TIMEZONE.key if hasattr(VOICE_TIMEZONE, 'key') else 'UTC'})", color="#f2f3f5", loc="left", pad=14)
    figure.tight_layout(pad=1.8)
    output = io.BytesIO()
    figure.savefig(output, format="png", dpi=160, facecolor=figure.get_facecolor(), bbox_inches="tight")
    plt.close(figure)
    output.seek(0)
    return output


def render_voice_dashboard(member: discord.Member, periods: dict[int, int], rooms: list[dict],
                           hourly: list[int], session_counts: list[int], total_seconds: int,
                           companions: list[dict],
                           avatar_bytes: bytes | None = None) -> io.BytesIO:
    """Render a compact profile dashboard image in the style of the supplied reference."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    import numpy as np

    bg, panel, inner, fg, muted = "#1f2225", "#303338", "#202326", "#e1e3e5", "#aeb2b7"
    fig = plt.figure(figsize=(12.8, 8.2), facecolor=bg)
    fig.text(.13, .91, member.display_name[:22], color=fg, fontsize=23, weight="bold")
    fig.text(.13, .865, f"{member.name}  ·  Voice profile", color=muted, fontsize=13)
    avatar_ax = fig.add_axes([.035, .855, .075, .11])
    avatar_ax.set_axis_off()
    if avatar_bytes:
        avatar_ax.imshow(plt.imread(io.BytesIO(avatar_bytes)))
    created = member.created_at.strftime("%b %d, %Y").replace(" 0", " ")
    joined = member.joined_at.strftime("%b %d, %Y").replace(" 0", " ") if member.joined_at else "Unknown"
    fig.text(.64, .91, f"ACCOUNT CREATED\n{created}", color=fg, fontsize=11, linespacing=1.8,
             bbox=dict(boxstyle="round,pad=.7", facecolor=panel, edgecolor="none"))
    fig.text(.82, .91, f"JOINED SERVER\n{joined}", color=fg, fontsize=11, linespacing=1.8,
             bbox=dict(boxstyle="round,pad=.7", facecolor=panel, edgecolor="none"))

    def card(x, y, w, h, title):
        ax = fig.add_axes([x, y, w, h]); ax.set_axis_off()
        ax.add_patch(FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=.02,rounding_size=.04",
                                    transform=ax.transAxes, facecolor=panel, edgecolor="none"))
        ax.text(.04, .85, title, transform=ax.transAxes, color=fg, fontsize=15, weight="bold", va="center")
        return ax

    summary = card(.03, .59, .94, .22, "VOICE ACTIVITY")
    for idx, days in enumerate((1, 7, 30)):
        seconds = periods.get(days, 0) if days != 30 else sum(hourly)
        x = .05 + idx * .31
        summary.add_patch(FancyBboxPatch((x, .18), .28, .42, boxstyle="round,pad=.015,rounding_size=.04",
                                         transform=summary.transAxes, facecolor=inner, edgecolor="none"))
        summary.text(x + .025, .39, f"{days}d", transform=summary.transAxes, color=fg, fontsize=15, weight="bold", va="center")
        summary.text(x + .105, .39, f"{seconds / 3600:.2f} hours", transform=summary.transAxes, color=muted, fontsize=13, va="center")
    summary.text(.74, .08, f"Lifetime total  {format_duration(total_seconds)}", transform=summary.transAxes,
                 color=muted, fontsize=10, ha="right")

    top = card(.03, .36, .45, .19, "TOP VOICE CHANNELS · 30 DAYS")
    live_channel = member.voice.channel if member.voice else None
    valid_rooms = [(member.guild.get_channel(r["channel_id"]), r) for r in rooms]
    valid_rooms = [(c, r) for c, r in valid_rooms if c is not None]
    if live_channel and all(c.id != live_channel.id for c, _ in valid_rooms):
        valid_rooms.insert(0, (live_channel, {"total_seconds": 0}))
    for i, (channel, data) in enumerate(valid_rooms[:2]):
        y = .48 - i * .38
        top.add_patch(FancyBboxPatch((.04, y - .16), .92, .30, boxstyle="round,pad=.01,rounding_size=.04",
                                     transform=top.transAxes, facecolor=inner, edgecolor="none"))
        top.text(.09, y, channel.name[:23], transform=top.transAxes, color=fg, fontsize=12, va="center")
        top.text(.92, y, format_duration(data["total_seconds"]), transform=top.transAxes, color=muted,
                 fontsize=12, ha="right", va="center")
    if not valid_rooms:
        top.text(.07, .42, "No voice channel data", transform=top.transAxes, color=muted, fontsize=12)

    friends = card(.51, .36, .46, .19, "VOICE COMPANIONS · ALL TIME")
    if companions:
        for i, item in enumerate(companions[:3]):
            other = member.guild.get_member(int(item["user_id"]))
            name = other.display_name if other else (item.get("member_name") or "Former member")
            y = .54 - i * .27
            friends.text(.06, y, f"{i + 1}.  {name[:23]}", transform=friends.transAxes,
                         color=fg, fontsize=11, va="center")
            friends.text(.94, y, format_duration(int(item["total_seconds"])), transform=friends.transAxes,
                         color=muted, fontsize=11, ha="right", va="center")
    else:
        friends.text(.06, .42, "No companion data", transform=friends.transAxes, color=muted, fontsize=12)

    chart_panel = card(.03, .055, .94, .28, "VOICE ACTIVITY BY HOUR")
    ax = fig.add_axes([.075, .095, .85, .15], facecolor=panel)
    hours = np.arange(24)
    smooth = np.linspace(0, 23, 200)
    values = np.asarray(hourly, dtype=float) / 60
    starts = np.asarray(session_counts, dtype=float)
    voice = np.interp(smooth, hours, values); visits = np.interp(smooth, hours, starts)
    voice = voice / max(float(voice.max()), 1e-9)
    visits = visits / max(float(visits.max()), 1e-9)
    ax.plot(smooth, visits, color="#39b85a", lw=2.5)
    ax.plot(smooth, voice, color="#df4f91", lw=2.5)
    ax.set_xlim(0, 23); ax.set_ylim(0, 1.08); ax.set_xticks([]); ax.set_yticks([])
    for spine in ax.spines.values(): spine.set_visible(False)
    fig.text(.04, .025, f"Server lookback: Last 30 days  ·  Timezone: {getattr(VOICE_TIMEZONE, 'key', 'UTC')}",
             color=muted, fontsize=10)
    output = io.BytesIO(); fig.savefig(output, format="png", dpi=140, facecolor=bg); plt.close(fig)
    output.seek(0)
    return output
