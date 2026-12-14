"""Seleção do assunto antes da criação do ticket."""
import time
import discord
from config import ADM_CONFIANCA
from tickets.dados import ler_dados_ticket, atualizar_dados_ticket, proximo_numero_ticket
from tickets.botoes import TicketCloseView


CATEGORIAS = {
    "skins": "Ativação de skins",
    "mapa": "Mapa Conexão",
    "compras": "Comprar HUDs ou scripts",
    "outros": "Outros assuntos"
}


class CategoriaSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label=nome, value=chave, emoji=emoji)
            for chave, nome, emoji in [
                ("skins", CATEGORIAS["skins"], "🎨"),
                ("mapa", CATEGORIAS["mapa"], "🗺️"),
                ("compras", CATEGORIAS["compras"], "🛒"),
                ("outros", CATEGORIAS["outros"], "💬"),
            ]
        ]
        super().__init__(
            placeholder="Selecione o motivo do atendimento...",
            min_values=1, max_values=1, options=options,
            custom_id="ticket:categoria"
        )

    async def callback(self, interaction):
        await criar_ticket(interaction, self.values[0])


class CategoriaTicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(CategoriaSelect())


async def criar_ticket(interaction, categoria_id):
    guild = interaction.guild
    membro = interaction.user
    painel = interaction.channel
    if not guild or not isinstance(painel, discord.TextChannel):
        return await interaction.response.send_message("Não foi possível identificar o servidor/canal.", ephemeral=True)

    for canal in guild.text_channels:
        dados = ler_dados_ticket(canal)
        if dados.get("owner_id") == membro.id:
            return await interaction.response.send_message(
                f"Você já possui um ticket aberto: {canal.mention}", ephemeral=True
            )

    categoria_nome = CATEGORIAS.get(categoria_id, CATEGORIAS["outros"])
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        numero = await proximo_numero_ticket(guild.id)
        nome = "".join(c if c.isalnum() or c == "-" else "-" for c in membro.display_name.lower()).strip("-")[:65] or "usuario"
        agora = int(time.time())
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            membro: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
                attach_files=True, embed_links=True
            )
        }
        dono = guild.get_member(guild.owner_id)
        if dono:
            overwrites[dono] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
                manage_channels=True
            )
        for cargo in guild.roles:
            if cargo.permissions.administrator or cargo.permissions.manage_channels:
                overwrites[cargo] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    manage_channels=True
                )
        for user_id in ADM_CONFIANCA:
            staff = guild.get_member(user_id)
            if staff:
                overwrites[staff] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True,
                    manage_channels=True
                )
        if guild.me:
            overwrites[guild.me] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
                manage_channels=True
            )
        topic = (
            f"ticket_owner:{membro.id}|ticket_numero:{numero}|ticket_aberto:{agora}"
            f"|ticket_alertado:0|ticket_respondido:0|ticket_assumido_por:0"
            f"|ticket_ultima_atividade:{agora}|ticket_tipo:{categoria_id}"
        )
        canal = await guild.create_text_channel(
            name=f"🎫・{nome}-{numero}"[:100],
            category=painel.category,
            topic=topic,
            overwrites=overwrites,
            reason=f"Ticket ({categoria_nome}) aberto por {membro}"
        )
        embed = discord.Embed(
            title=f"🎫 Atendimento #{numero}",
            description=(
                f"Olá, {membro.mention}!\n\n"
                "Seu atendimento foi criado. Explique o que precisa e aguarde a equipe.\n\n"
                f"🗂️ **Assunto:** {categoria_nome}\n"
                f"🕒 **Criado:** <t:{agora}:R>"
            ),
            color=0x5865F2
        )
        embed.add_field(name="📌 Protocolo", value=f"`#{numero}`", inline=True)
        embed.add_field(name="👤 Solicitante", value=membro.mention, inline=True)
        embed.add_field(
            name="📨 Próximo passo",
            value="Envie sua mensagem neste canal. Você pode anexar imagens ou arquivos.",
            inline=False
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text=f"{guild.name} • Central de Atendimento")
        msg = await canal.send(content=membro.mention, embed=embed, view=TicketCloseView())
        await atualizar_dados_ticket(canal, msg_controle_id=msg.id)
        await interaction.followup.send(f"✅ Ticket criado: {canal.mention}", ephemeral=True)
    except discord.Forbidden:
        await interaction.followup.send("❌ Não tenho permissão para criar o ticket. Verifique permissões e hierarquia.", ephemeral=True)
    except Exception as erro:
        print(f"Erro criando ticket por categoria: {erro}")
        await interaction.followup.send("❌ Ocorreu um erro ao criar seu ticket.", ephemeral=True)
