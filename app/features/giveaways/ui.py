from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import discord

from app.features.embeds.ui import (DesignAuthorModal, DesignContentModal, DesignFooterModal,
                                    DesignImagesModal)


def giveaway_embed(giveaway: dict, entrants: list[dict]) -> discord.Embed:
    ended = giveaway.get("status") != "active"
    end = datetime.fromisoformat(giveaway["ends_at"].replace("Z", "+00:00"))
    design = giveaway.get("embed_design") or giveaway
    description = (design.get("description") or "").strip()
    description += (("\n\n" if description else "") + f"## {giveaway['prize']}\n\n"
                    f"Người thắng: **{giveaway['winner_count']}**\n"
                    f"Kết thúc: <t:{int(end.timestamp())}:R>\n\n"
                    f"{'🔒 Giveaway đã kết thúc' if ended else 'Nhấn nút bên dưới để tham gia!'}")
    embed = discord.Embed(title=design.get("embed_title") or "🎉 Giveaway", description=description,
                          color=int(design.get("embed_color") or discord.Color.gold().value))
    if design.get("author_name"):
        embed.set_author(name=design["author_name"], icon_url=design.get("author_icon_url"))
    embed.add_field(name="Người tham gia", value=str(len(entrants)), inline=True)
    if ended:
        winners = giveaway.get("winners") or []
        embed.add_field(name="Kết quả", value=(" ".join(f"<@{uid}>" for uid in winners) if winners else "Không có người tham gia."), inline=False)
    footer = design.get("footer_text")
    embed.set_footer(text=(footer + " · " if footer else "") + f"Giveaway ID: {giveaway['id']}",
                     icon_url=design.get("footer_icon_url"))
    if design.get("thumbnail_url"):
        embed.set_thumbnail(url=design["thumbnail_url"])
    if design.get("image_url"):
        embed.set_image(url=design["image_url"])
    return embed


class GiveawayDraftView(discord.ui.View):
    def __init__(self, owner_id: int, draft: dict, templates: list[dict]):
        super().__init__(timeout=900)
        self.owner_id, self.draft, self.templates = owner_id, draft, templates
        if templates:
            select = discord.ui.Select(placeholder="Chọn mẫu embed đã lưu", row=0,
                options=[discord.SelectOption(label=item["name"][:100], value=str(item["id"]),
                                              description=(item.get("embed_title") or "Mẫu embed")[:100])
                         for item in templates[:25]])
            select.callback = self.select_template
            self.add_item(select)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Chỉ người tạo bản nháp mới thao tác được.", ephemeral=True)
            return False
        return True

    async def select_template(self, interaction: discord.Interaction):
        item = next((row for row in self.templates if str(row["id"]) == interaction.data["values"][0]), None)
        if item:
            for key in ("embed_title", "description", "embed_color", "thumbnail_url", "image_url",
                        "author_name", "author_icon_url", "footer_text", "footer_icon_url"):
                self.draft[key] = item.get(key)
        await interaction.response.edit_message(embed=giveaway_embed(self.draft, []), view=self)

    @discord.ui.button(label="✏️ Nội dung", style=discord.ButtonStyle.secondary, row=1)
    async def content(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignContentModal(self.draft))

    @discord.ui.button(label="👤 Author", style=discord.ButtonStyle.secondary, row=1)
    async def author(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignAuthorModal(self.draft))

    @discord.ui.button(label="📌 Footer", style=discord.ButtonStyle.secondary, row=1)
    async def footer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignFooterModal(self.draft))

    @discord.ui.button(label="🖼️ Ảnh", style=discord.ButtonStyle.secondary, row=1)
    async def images(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignImagesModal(self.draft))

    @discord.ui.button(label="👀 Xem trước", style=discord.ButtonStyle.primary, row=2)
    async def preview(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(embed=giveaway_embed(self.draft, []), view=self)

    @discord.ui.button(label="🚀 Đăng Giveaway", style=discord.ButtonStyle.success, row=2)
    async def publish(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            giveaway_id = self.draft["id"]
            await interaction.client.create_giveaway(self.draft)
            channel = interaction.client.get_channel(int(self.draft["channel_id"])) or await interaction.client.fetch_channel(int(self.draft["channel_id"]))
            message = await channel.send(embed=giveaway_embed(self.draft, []), view=GiveawayView(giveaway_id))
            await interaction.client.set_giveaway_message(giveaway_id, message.id)
            await interaction.followup.send(f"🎉 Giveaway đã đăng: {message.jump_url}", ephemeral=True)
            self.stop()
        except Exception:
            await interaction.followup.send("Không đăng được giveaway. Kiểm tra migration Supabase và quyền của bot.", ephemeral=True)


class GiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: str, ended: bool = False):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id
        button = discord.ui.Button(label="🎉 Tham gia", style=discord.ButtonStyle.success,
                                   custom_id=f"giveaway:join:{giveaway_id}", disabled=ended)
        button.callback = self.join
        self.add_item(button)

    async def join(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message("Chỉ có thể tham gia trong server.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            result = await interaction.client.join_giveaway(self.giveaway_id, interaction.user.id, interaction.user.display_name)
            if result == "closed":
                await interaction.followup.send("Giveaway này đã kết thúc.", ephemeral=True)
                return
            if result == "already_joined":
                message = "Bạn đã tham gia Giveaway này rồi. Nếu muốn, bạn có thể rời Giveaway bằng nút bên dưới."
                leave_view = LeaveGiveawayView(self.giveaway_id)
            else:
                message = "✅ Bạn đã tham gia Giveaway!"
                leave_view = None
            await interaction.followup.send(message, view=leave_view, ephemeral=True)
            asyncio.create_task(interaction.client.refresh_active_giveaway_message(self.giveaway_id))
        except Exception:
            await interaction.followup.send("Không thể ghi nhận lượt tham gia. Hãy thử lại sau.", ephemeral=True)


class LeaveGiveawayView(discord.ui.View):
    def __init__(self, giveaway_id: str):
        super().__init__(timeout=900)
        self.giveaway_id = giveaway_id

    @discord.ui.button(label="↩️ Rời Giveaway", style=discord.ButtonStyle.danger)
    async def leave(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            removed = await interaction.client.leave_giveaway(self.giveaway_id, interaction.user.id)
            if removed:
                await interaction.followup.send("Bạn đã rời Giveaway.", ephemeral=True)
                asyncio.create_task(interaction.client.refresh_active_giveaway_message(self.giveaway_id))
            else:
                await interaction.followup.send("Bạn chưa tham gia hoặc Giveaway đã kết thúc.", ephemeral=True)
            self.stop()
            for child in self.children:
                child.disabled = True
            try:
                await interaction.message.edit(view=self)
            except discord.HTTPException:
                pass
        except Exception:
            await interaction.followup.send("Không thể rời Giveaway lúc này. Hãy thử lại sau.", ephemeral=True)

