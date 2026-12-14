"""Tradução de mensagens por resposta e envio traduzido."""
import discord
from discord.ext import commands
from config import bot

IDIOMAS = {
    "ingles": "en", "inglês": "en", "english": "en",
    "portugues": "pt", "português": "pt", "espanhol": "es", "espanhol": "es",
    "frances": "fr", "francês": "fr", "alemao": "de", "alemão": "de",
    "italiano": "it", "japones": "ja", "japonês": "ja",
    "coreano": "ko", "chines": "zh-CN", "chinês": "zh-CN",
    "russo": "ru", "arabe": "ar", "árabe": "ar"
}


def traduzir_texto(texto, destino):
    try:
        from deep_translator import GoogleTranslator
    except ImportError:
        raise RuntimeError("Dependência ausente. Instale com: pip install -r requirements.txt")
    codigo = IDIOMAS.get(destino.lower(), destino.lower())
    return GoogleTranslator(source="auto", target=codigo).translate(texto)


def somente_dono(ctx):
    return bool(ctx.guild and ctx.author.id == ctx.guild.owner_id)


@bot.command(name="traduzir")
@commands.guild_only()
async def traduzir(ctx, *, idioma="portugues"):
    """Responda a uma mensagem com !traduzir ingles (resultado chega por DM)."""
    if not somente_dono(ctx):
        return
    if not ctx.message.reference or not ctx.message.reference.message_id:
        return await ctx.send("Responda à mensagem que deseja traduzir e use `!traduzir ingles`.")
    try:
        original = await ctx.channel.fetch_message(ctx.message.reference.message_id)
        if not original.content:
            return await ctx.send("A mensagem respondida não contém texto para traduzir.")
        resultado = await bot.loop.run_in_executor(None, traduzir_texto, original.content, idioma)
        embed = discord.Embed(
            title=f"🌐 Tradução • {idioma}",
            description=resultado[:4000],
            color=0x5865F2
        )
        embed.add_field(name="Mensagem original", value=original.content[:1000], inline=False)
        await ctx.author.send(embed=embed)
        await ctx.send("✅ Tradução enviada somente para suas mensagens privadas.")
    except discord.Forbidden:
        await ctx.send("❌ Não consegui enviar DM. Ative mensagens privadas do servidor.")
    except Exception as erro:
        await ctx.send(f"❌ Não consegui traduzir: {str(erro)[:300]}")


@bot.command(name="enviartraduzido", aliases=["falar"])
@commands.guild_only()
async def enviartraduzido(ctx, idioma: str, membro: discord.Member, *, texto: str):
    """Traduz o texto digitado e envia no canal, mencionando o destinatário."""
    if not somente_dono(ctx):
        return
    try:
        resultado = await bot.loop.run_in_executor(None, traduzir_texto, texto, idioma)
        await ctx.send(f"🌐 **Mensagem para {membro.mention}:**\n{resultado}")
    except Exception as erro:
        await ctx.send(f"❌ Não consegui traduzir: {str(erro)[:300]}")


async def setup(bot):
    pass
