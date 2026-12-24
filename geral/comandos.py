"""Comandos gerais do bot e painel de sugestões de conteúdo."""
import discord
from discord.ext import commands

from config import bot, MEU_ID


class SugestaoConteudoModal(discord.ui.Modal, title="🎬 Sugerir conteúdo"):
    sugestao = discord.ui.TextInput(
        label="Que tipo de conteúdo você gostaria de ver?",
        placeholder="Ex.: vídeos de dicas, tutoriais, desafios, novidades...",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=1000,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        texto = str(self.sugestao.value).strip()
        if len(texto) < 3:
            await interaction.response.send_message(
                "❌ Escreva um pouco mais sobre sua sugestão.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)

        try:
            administrador = bot.get_user(MEU_ID)
            if administrador is None:
                administrador = await bot.fetch_user(MEU_ID)

            embed = discord.Embed(
                title="🎬 Nova sugestão de conteúdo",
                description=texto,
                color=0x2ECC71,
                timestamp=discord.utils.utcnow()
            )
            embed.add_field(
                name="Quem sugeriu",
                value=f"{interaction.user.mention}\n`{interaction.user}`",
                inline=False
            )
            embed.add_field(
                name="Servidor",
                value=(interaction.guild.name if interaction.guild else "Mensagem privada"),
                inline=True
            )
            embed.add_field(
                name="Canal",
                value=(interaction.channel.mention if interaction.guild and interaction.channel else "N/A"),
                inline=True
            )
            embed.set_footer(text=f"ID do usuário: {interaction.user.id}")

            await administrador.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none()
            )

            await interaction.followup.send(
                "✅ Sua sugestão foi enviada! Obrigado por ajudar com ideias para os próximos conteúdos.",
                ephemeral=True
            )

        except discord.Forbidden:
            await interaction.followup.send(
                "❌ Não consegui enviar sua sugestão ao administrador. A mensagem privada dele pode estar bloqueada.",
                ephemeral=True
            )
        except discord.HTTPException as erro:
            print(f"Erro enviando sugestão de conteúdo por DM: {erro}")
            await interaction.followup.send(
                "❌ Ocorreu um erro ao enviar sua sugestão. Tente novamente mais tarde.",
                ephemeral=True
            )


class SugestaoConteudoView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Enviar sugestão",
        emoji="🎬",
        style=discord.ButtonStyle.success,
        custom_id="sugestao_conteudo:abrir"
    )
    async def enviar_sugestao(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await interaction.response.send_modal(SugestaoConteudoModal())


@bot.command(name="painelsugestao", aliases=["painelsugestoes", "sugestoes"])
async def painel_sugestao(ctx, canal: discord.TextChannel):
    """Publica o painel de sugestões no canal escolhido pelo dono do servidor."""
    if not ctx.guild or ctx.author.id != ctx.guild.owner_id:
        return

    embed = discord.Embed(
        title="🎬 Sugestões de conteúdo",
        description=(
            "Tem alguma ideia de conteúdo que gostaria de ver por aqui?\n\n"
            "Clique no botão abaixo e conte o que você gostaria que fosse postado. "
            "Sua sugestão será enviada diretamente para a administração.\n\n"
            "**Não precisa mandar link de vídeo.** Basta descrever sua ideia!"
        ),
        color=0x2ECC71
    )
    embed.set_footer(text="Sua sugestão será recebida no privado pelo administrador.")

    try:
        await canal.send(embed=embed, view=SugestaoConteudoView())
        await ctx.send(f"✅ Painel de sugestões publicado em {canal.mention}.")
    except discord.Forbidden:
        await ctx.send("❌ Não tenho permissão para enviar mensagens nesse canal.")
    except discord.HTTPException as erro:
        print(f"Erro publicando painel de sugestões: {erro}")
        await ctx.send("❌ Não consegui publicar o painel nesse canal.")


@bot.command(name="comandos", aliases=["ajudaadmin", "helpadmin"])
async def comandos(ctx):
    if not ctx.guild or ctx.author.id != ctx.guild.owner_id:
        return

    categorias = {
        "🛡️ Administração": ["bloquear", "desbloquear", "mute", "desmute"],
        "🎫 Tickets": ["ticket"],
        "📞 Calls": ["painelcall", "callinfo", "liberar"],
        "🧩 HUDs": ["painelhuds", "addhud"],
        "🌐 Tradução": ["traduzir", "enviartraduzido"],
        "💾 Backup": ["atualizar", "restaurar"],
        "🧹 Geral": ["limpar", "recursos", "painel", "painelsugestao"],
        "🎨 Skins": ["painelskins"],
    }
    linhas = []
    existentes = {cmd.name for cmd in bot.commands}
    for titulo, nomes in categorias.items():
        disponiveis = [f"`!{nome}`" for nome in nomes if nome in existentes]
        if disponiveis:
            linhas.append(f"**{titulo}**\n" + " • ".join(disponiveis))

    # Lista também subcomandos de grupos, como !ticket painel.
    subcomandos = []
    for grupo in bot.commands:
        if isinstance(grupo, commands.Group):
            for sub in grupo.commands:
                subcomandos.append(f"`!{grupo.qualified_name} {sub.qualified_name}`")
    if subcomandos:
        linhas.append("**📂 Subcomandos**\n" + " • ".join(subcomandos))

    embed = discord.Embed(
        title="📚 Central de comandos",
        description="\n\n".join(linhas) or "Nenhum comando encontrado.",
        color=0x5865F2
    )
    embed.set_footer(text=f"{len(bot.commands)} comandos principais • Visível somente para o dono")
    await ctx.send(embed=embed)


async def setup(bot):
    # Registra o botão persistente para continuar funcionando após reinícios.
    bot.add_view(SugestaoConteudoView())
