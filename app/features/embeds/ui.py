from __future__ import annotations

import discord


def default_design() -> dict:
    return {"embed_title": "Tiêu đề", "description": "Nội dung của bạn sẽ hiển thị ở đây.",
            "embed_color": 0xD8A7FF, "thumbnail_url": None, "image_url": None,
            "author_name": None, "author_icon_url": None, "footer_text": None, "footer_icon_url": None}


def build_design_embed(data: dict, fallback_title: str = "Xem trước embed") -> discord.Embed:
    embed = discord.Embed(title=data.get("embed_title") or fallback_title,
                          description=data.get("description") or " ",
                          color=int(data.get("embed_color") or 0xD8A7FF))
    if data.get("author_name"):
        embed.set_author(name=data["author_name"], icon_url=data.get("author_icon_url"))
    if data.get("thumbnail_url"):
        embed.set_thumbnail(url=data["thumbnail_url"])
    if data.get("image_url"):
        embed.set_image(url=data["image_url"])
    if data.get("footer_text"):
        embed.set_footer(text=data["footer_text"], icon_url=data.get("footer_icon_url"))
    return embed


def valid_url(value: str) -> bool:
    return not value or value.startswith("https://")


class DesignContentModal(discord.ui.Modal, title="✏️ Nội dung embed"):
    title_text = discord.ui.TextInput(label="Tiêu đề", max_length=100, required=False)
    description_text = discord.ui.TextInput(label="Mô tả", style=discord.TextStyle.paragraph, max_length=1500, required=False)
    color_text = discord.ui.TextInput(label="Màu HEX", max_length=7, default="#D8A7FF", required=True)

    def __init__(self, data: dict):
        super().__init__()
        self.data = data
        self.title_text.default = data.get("embed_title") or ""
        self.description_text.default = data.get("description") or ""
        self.color_text.default = f"#{int(data.get('embed_color') or 0xD8A7FF):06X}"

    async def on_submit(self, interaction: discord.Interaction):
        color = str(self.color_text).strip().lstrip("#")
        if len(color) != 6 or any(c not in "0123456789abcdefABCDEF" for c in color):
            await interaction.response.send_message("Màu cần có dạng `#D8A7FF`.", ephemeral=True)
            return
        self.data.update({"embed_title": str(self.title_text).strip() or None,
                          "description": str(self.description_text).strip() or None,
                          "embed_color": int(color, 16)})
        await interaction.response.send_message("✅ Nội dung embed đã cập nhật.", ephemeral=True)


class DesignAuthorModal(discord.ui.Modal, title="👤 Chỉnh author"):
    name = discord.ui.TextInput(label="Tên author", max_length=100, required=False)
    icon_url = discord.ui.TextInput(label="Avatar URL (https://)", max_length=300, required=False)

    def __init__(self, data: dict):
        super().__init__(); self.data = data
        self.name.default = data.get("author_name") or ""
        self.icon_url.default = data.get("author_icon_url") or ""

    async def on_submit(self, interaction: discord.Interaction):
        name, icon = str(self.name).strip() or None, str(self.icon_url).strip() or None
        if not valid_url(icon or ""):
            await interaction.response.send_message("Avatar cần là URL `https://`.", ephemeral=True); return
        self.data.update({"author_name": name, "author_icon_url": icon})
        await interaction.response.send_message("✅ Author đã cập nhật.", ephemeral=True)


class DesignFooterModal(discord.ui.Modal, title="📌 Chỉnh footer"):
    text = discord.ui.TextInput(label="Nội dung footer", max_length=300, required=False)
    icon_url = discord.ui.TextInput(label="Icon URL (https://)", max_length=300, required=False)

    def __init__(self, data: dict):
        super().__init__(); self.data = data
        self.text.default = data.get("footer_text") or ""
        self.icon_url.default = data.get("footer_icon_url") or ""

    async def on_submit(self, interaction: discord.Interaction):
        text, icon = str(self.text).strip() or None, str(self.icon_url).strip() or None
        if not valid_url(icon or ""):
            await interaction.response.send_message("Icon cần là URL `https://`.", ephemeral=True); return
        self.data.update({"footer_text": text, "footer_icon_url": icon})
        await interaction.response.send_message("✅ Footer đã cập nhật.", ephemeral=True)


class DesignImagesModal(discord.ui.Modal, title="🖼️ Chỉnh hình ảnh"):
    thumbnail = discord.ui.TextInput(label="Thumbnail URL (https://)", max_length=300, required=False)
    banner = discord.ui.TextInput(label="Banner URL (https://)", max_length=300, required=False)

    def __init__(self, data: dict):
        super().__init__(); self.data = data
        self.thumbnail.default = data.get("thumbnail_url") or ""
        self.banner.default = data.get("image_url") or ""

    async def on_submit(self, interaction: discord.Interaction):
        thumbnail, banner = str(self.thumbnail).strip() or None, str(self.banner).strip() or None
        if not valid_url(thumbnail or "") or not valid_url(banner or ""):
            await interaction.response.send_message("Ảnh cần là URL `https://`.", ephemeral=True); return
        self.data.update({"thumbnail_url": thumbnail, "image_url": banner})
        await interaction.response.send_message("✅ Hình ảnh đã cập nhật.", ephemeral=True)


class EmbedDesignView(discord.ui.View):
    def __init__(self, owner_id: int, data: dict | None = None, templates: list[dict] | None = None):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.data = {**default_design(), **(data or {})}
        self.templates = templates or []
        self.template_id = None
        if self.templates:
            select = discord.ui.Select(
                placeholder="Chọn mẫu để chỉnh sửa hoặc lưu đè",
                options=[discord.SelectOption(label=row["name"][:100], value=str(row["id"]))
                         for row in self.templates[:25]], row=2,
            )
            select.callback = self.select_template
            self.add_item(select)

    async def select_template(self, interaction: discord.Interaction):
        selected_id = interaction.data["values"][0]
        template = next((row for row in self.templates if str(row["id"]) == selected_id), None)
        if template:
            self.template_id = str(template["id"])
            for key in ("embed_title", "description", "embed_color", "thumbnail_url", "image_url",
                        "author_name", "author_icon_url", "footer_text", "footer_icon_url"):
                self.data[key] = template.get(key)
        await interaction.response.edit_message(embed=build_design_embed(self.data), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Chỉ người tạo bản thiết kế mới chỉnh sửa được.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="✏️ Nội dung", style=discord.ButtonStyle.secondary, row=0)
    async def content(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignContentModal(self.data))

    @discord.ui.button(label="👤 Author", style=discord.ButtonStyle.secondary, row=0)
    async def author(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignAuthorModal(self.data))

    @discord.ui.button(label="📌 Footer", style=discord.ButtonStyle.secondary, row=0)
    async def footer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignFooterModal(self.data))

    @discord.ui.button(label="🖼️ Ảnh", style=discord.ButtonStyle.secondary, row=0)
    async def images(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DesignImagesModal(self.data))

    @discord.ui.button(label="👀 Xem trước", style=discord.ButtonStyle.primary, row=1)
    async def preview(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(embed=build_design_embed(self.data), view=self)

    @discord.ui.button(label="💾 Lưu mẫu", style=discord.ButtonStyle.success, row=1)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.guild_id is None:
            await interaction.response.send_message("Chỉ lưu mẫu trong server được.", ephemeral=True)
            return
        selected = next((row for row in self.templates if str(row["id"]) == self.template_id), None)
        await interaction.response.send_modal(SaveDesignModal(self.data, self.template_id,
                                                               selected.get("name") if selected else None))


class SaveDesignModal(discord.ui.Modal, title="💾 Lưu mẫu embed"):
    name = discord.ui.TextInput(label="Tên mẫu", max_length=60, required=True)

    def __init__(self, data: dict, template_id: str | None = None, template_name: str | None = None):
        super().__init__(); self.data = data; self.template_id = template_id
        self.name.default = template_name or ""

    async def on_submit(self, interaction: discord.Interaction):
        payload = {key: self.data.get(key) for key in (
            "embed_title", "description", "embed_color", "thumbnail_url", "image_url",
            "author_name", "author_icon_url", "footer_text", "footer_icon_url")}
        payload.update({"guild_id": interaction.guild_id, "owner_id": interaction.user.id,
                        "name": str(self.name).strip()})
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            templates = await interaction.client.list_poll_templates(interaction.guild_id)
            existing = next((row for row in templates if str(row["id"]) == self.template_id), None) if self.template_id else None
            if existing is None:
                existing = next((row for row in templates if row["name"].casefold() == payload["name"].casefold()), None)
            if existing:
                is_admin = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.manage_guild
                if int(existing["owner_id"]) != interaction.user.id and not is_admin:
                    await interaction.followup.send("Bạn chỉ có thể lưu đè mẫu do mình tạo (hoặc cần quyền quản lý server).", ephemeral=True)
                    return
                await interaction.client.update_poll_template(interaction.guild_id, existing["id"], payload)
                await interaction.followup.send(f"Đã cập nhật đè mẫu **{payload['name']}**.", ephemeral=True)
            else:
                await interaction.client.save_poll_template(payload)
                await interaction.followup.send(f"Đã lưu mẫu mới **{payload['name']}**. Dùng `/embed templates` để xem các mẫu.", ephemeral=True)
        except Exception:
            await interaction.followup.send("Không lưu được mẫu. Có thể tên mẫu đã tồn tại hoặc migration chưa chạy.", ephemeral=True)
