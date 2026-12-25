from __future__ import annotations

import discord
from discord import app_commands

from app.features.embeds.ui import EmbedDesignView, build_design_embed, default_design


class EmbedGroup(app_commands.Group):
    def __init__(self):
        super().__init__(name="embed", description="Thiết kế embed dùng chung cho bot")

    @app_commands.command(name="create", description="Mở bảng thiết kế và lưu mẫu embed dùng lại")
    async def create(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("Chỉ dùng trong server.", ephemeral=True)
            return
        view = EmbedDesignView(interaction.user.id)
        await interaction.response.send_message(
            "🎨 **Bảng thiết kế embed**\nChỉnh nội dung, màu, author, footer và hình ảnh. Lưu mẫu để dùng khi tạo giveaway.",
            embed=build_design_embed(view.data), view=view, ephemeral=True,
        )

    @app_commands.command(name="templates", description="Xem các mẫu embed đã lưu trong server")
    async def templates(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("Chỉ dùng trong server.", ephemeral=True)
            return
        try:
            templates = await interaction.client.list_poll_templates(interaction.guild.id)
        except Exception:
            await interaction.response.send_message("Không tải được mẫu embed.", ephemeral=True)
            return
        if not templates:
            await interaction.response.send_message("Chưa có mẫu. Dùng `/embed create` để thiết kế.", ephemeral=True)
            return
        lines = [f"• **{row['name']}** — {row.get('embed_title') or 'Không có tiêu đề'}" for row in templates]
        await interaction.response.send_message("**Mẫu embed của server**\n" + "\n".join(lines)[:1800], ephemeral=True)
