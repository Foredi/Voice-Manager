from __future__ import annotations

from datetime import datetime, timedelta, timezone
import uuid

import discord
from discord import app_commands

from app.features.giveaways.ui import GiveawayDraftView, giveaway_embed
from app.features.embeds.ui import default_design


class GiveawayCreateModal(discord.ui.Modal, title="🎉 Tạo Giveaway"):
    prize = discord.ui.TextInput(label="Phần thưởng", max_length=200, placeholder="Ví dụ: Nitro 1 tháng", required=True)
    winners = discord.ui.TextInput(label="Số người thắng", max_length=2, default="1", required=True)
    duration = discord.ui.TextInput(label="Thời lượng (30m, 2h, 3d)", max_length=8, default="24h", required=True)
    channel_id = discord.ui.TextInput(label="ID kênh (để trống = kênh hiện tại)", max_length=20, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            winner_count = int(str(self.winners).strip())
            seconds = parse_duration(str(self.duration))
            if not 1 <= winner_count <= 20:
                raise ValueError
            if seconds is None or seconds < 60 or seconds > 365 * 86400:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("Nhập số người thắng từ 1–20 và thời lượng hợp lệ (1 phút–365 ngày, ví dụ `30m`, `2h`, `3d`).", ephemeral=True)
            return

        channel = interaction.channel
        requested_channel = str(self.channel_id).strip()
        if requested_channel:
            try:
                channel = interaction.guild.get_channel(int(requested_channel)) if interaction.guild else None
            except ValueError:
                channel = None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Không tìm thấy kênh văn bản. Hãy nhập Discord channel ID hợp lệ.", ephemeral=True)
            return

        giveaway_id = str(uuid.uuid4())
        row = {"id": giveaway_id, "guild_id": interaction.guild.id, "channel_id": channel.id,
               "message_id": None, "creator_id": interaction.user.id, "prize": str(self.prize).strip(),
               "winner_count": winner_count, "ends_at": (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat(),
               "status": "active", "winners": [], **default_design()}
        try:
            templates = await interaction.client.list_poll_templates(interaction.guild.id)
        except Exception:
            templates = []
        if templates:
            for key in ("embed_title", "description", "embed_color", "thumbnail_url", "image_url",
                        "author_name", "author_icon_url", "footer_text", "footer_icon_url"):
                row[key] = templates[0].get(key)
        view = GiveawayDraftView(interaction.user.id, row, templates)
        await interaction.response.send_message(
            f"🎉 **Bảng điều khiển Giveaway**\nPhần thưởng: **{row['prize']}** · {winner_count} người thắng · đăng tại {channel}\n"
            "Chọn mẫu embed hoặc chỉnh nội dung, màu sắc, ảnh và footer. Bấm **Đăng Giveaway** khi đã sẵn sàng.",
            embed=giveaway_embed(row, []), view=view, ephemeral=True,
        )


class GiveawayGroup(app_commands.Group):
    def __init__(self):
        super().__init__(name="giveaway", description="Tạo và quản lý giveaway")

    @app_commands.command(name="create", description="Tạo giveaway trong kênh được chọn")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def create(self, interaction: discord.Interaction):
        if not interaction.guild or interaction.channel is None:
            await interaction.response.send_message("Lệnh này chỉ dùng trong server.", ephemeral=True)
            return
        await interaction.response.send_modal(GiveawayCreateModal())

    @app_commands.command(name="entrants", description="Xem danh sách người tham gia giveaway")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def entrants(self, interaction: discord.Interaction, giveaway_id: str):
        giveaway = await interaction.client.get_giveaway(giveaway_id)
        if not giveaway or int(giveaway["guild_id"]) != interaction.guild_id:
            await interaction.response.send_message("Không tìm thấy giveaway trong server.", ephemeral=True)
            return
        rows = await interaction.client.list_giveaway_entrants(giveaway_id)
        lines = [f"• {row['display_name']} — `{row['user_id']}`" for row in rows]
        text = f"**{len(rows)} người tham gia**\n" + ("\n".join(lines) if lines else "Chưa có người tham gia.")
        await interaction.response.send_message(text[:1900], ephemeral=True)

    @app_commands.command(name="end", description="Kết thúc sớm giveaway và chọn người thắng")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def end(self, interaction: discord.Interaction, giveaway_id: str):
        await self._manage(interaction, giveaway_id, "end")

    @app_commands.command(name="cancel", description="Hủy giveaway")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def cancel(self, interaction: discord.Interaction, giveaway_id: str):
        await self._manage(interaction, giveaway_id, "cancel")

    @app_commands.command(name="reroll", description="Chọn lại người thắng giveaway đã kết thúc")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def reroll(self, interaction: discord.Interaction, giveaway_id: str):
        await self._manage(interaction, giveaway_id, "reroll")

    async def _manage(self, interaction: discord.Interaction, giveaway_id: str, action: str):
        if not interaction.guild:
            await interaction.response.send_message("Lệnh này chỉ dùng trong server.", ephemeral=True)
            return
        giveaway = await interaction.client.get_giveaway(giveaway_id)
        if not giveaway or int(giveaway["guild_id"]) != interaction.guild.id:
            await interaction.response.send_message("Không tìm thấy giveaway trong server.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            if action == "reroll":
                if giveaway["status"] != "ended":
                    await interaction.followup.send("Chỉ có thể reroll giveaway đã kết thúc.", ephemeral=True)
                    return
                giveaway = await interaction.client.draw_giveaway_winners(giveaway_id, reroll=True)
                await interaction.client.announce_giveaway_winners(giveaway, reroll=True)
            elif action == "cancel":
                if giveaway["status"] != "active":
                    await interaction.followup.send("Giveaway này không còn hoạt động.", ephemeral=True)
                    return
                giveaway = await interaction.client.close_giveaway(giveaway_id, cancelled=True)
            else:
                if giveaway["status"] != "active":
                    await interaction.followup.send("Giveaway này không còn hoạt động.", ephemeral=True)
                    return
                giveaway = await interaction.client.close_giveaway(giveaway_id)
            await interaction.client.refresh_giveaway_message(giveaway)
            if action == "reroll":
                await interaction.followup.send("🎉 Người thắng mới: " + (" ".join(f"<@{uid}>" for uid in giveaway.get("winners", [])) or "không có người tham gia."), ephemeral=True)
            elif action == "cancel":
                await interaction.followup.send("Đã hủy giveaway.", ephemeral=True)
            else:
                await interaction.followup.send("Đã kết thúc giveaway và công bố kết quả.", ephemeral=True)
        except Exception:
            await interaction.followup.send("Không xử lý được giveaway. Hãy kiểm tra log bot và migration Supabase.", ephemeral=True)


def parse_duration(value: str) -> int | None:
    import re
    match = re.fullmatch(r"\s*(\d+)\s*([mhd])\s*", value.lower())
    if not match:
        return None
    amount = int(match.group(1))
    return amount * {"m": 60, "h": 3600, "d": 86400}[match.group(2)]
