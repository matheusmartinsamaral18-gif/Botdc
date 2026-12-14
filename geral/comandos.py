"""Lista organizada de todos os comandos e subcomandos; somente o dono."""
import discord
from discord.ext import commands
from config import bot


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
        "🧹 Geral": ["limpar", "recursos", "painel"],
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
    pass
