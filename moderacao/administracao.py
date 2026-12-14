"""Ferramentas administrativas: bloqueio de canal e timeout temporário."""
import re
from datetime import timedelta

import discord
from discord.ext import commands

from config import bot


def parse_duracao(valor: str):
    """Aceita 30s, 15m, 2h ou 1d. Retorna timedelta ou None."""
    match = re.fullmatch(r"\s*(\d+)\s*(s|seg|segundo|segundos|m|min|minuto|minutos|h|hora|horas|d|dia|dias)\s*", valor.lower())
    if not match:
        return None
    quantidade = int(match.group(1))
    unidade = match.group(2)
    if quantidade <= 0:
        return None
    fator = 1 if unidade in ("s", "seg", "segundo", "segundos") else 60 if unidade in ("m", "min", "minuto", "minutos") else 3600 if unidade in ("h", "hora", "horas") else 86400
    segundos = quantidade * fator
    if segundos > 28 * 86400:
        return None
    return timedelta(seconds=segundos)


def formatar_duracao(delta):
    total = int(delta.total_seconds())
    if total % 86400 == 0:
        return f"{total // 86400} dia(s)"
    if total % 3600 == 0:
        return f"{total // 3600} hora(s)"
    if total % 60 == 0:
        return f"{total // 60} minuto(s)"
    return f"{total} segundo(s)"


def eh_dono(ctx):
    return bool(ctx.guild and ctx.author.id == ctx.guild.owner_id)


@bot.command(name="bloquear", aliases=["block", "trancar"])
@commands.guild_only()
async def bloquear(ctx, canal: discord.TextChannel = None):
    if not eh_dono(ctx):
        return
    canal = canal or ctx.channel
    overwrite = canal.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = False
    overwrite.add_reactions = False
    try:
        await canal.set_permissions(
            ctx.guild.default_role, overwrite=overwrite,
            reason=f"Canal bloqueado por {ctx.author}"
        )
        await ctx.send(f"🔒 {canal.mention} foi bloqueado. Somente cargos/membros com permissão específica poderão falar.")
    except discord.Forbidden:
        await ctx.send("❌ Não tenho permissão para alterar as permissões desse canal.")


@bot.command(name="desbloquear", aliases=["unlock", "destrancar"])
@commands.guild_only()
async def desbloquear(ctx, canal: discord.TextChannel = None):
    if not eh_dono(ctx):
        return
    canal = canal or ctx.channel
    overwrite = canal.overwrites_for(ctx.guild.default_role)
    overwrite.send_messages = None
    overwrite.add_reactions = None
    try:
        await canal.set_permissions(
            ctx.guild.default_role, overwrite=overwrite,
            reason=f"Canal desbloqueado por {ctx.author}"
        )
        await ctx.send(f"🔓 {canal.mention} foi desbloqueado. As permissões herdadas foram restauradas.")
    except discord.Forbidden:
        await ctx.send("❌ Não tenho permissão para alterar as permissões desse canal.")


@bot.command(name="mute", aliases=["timeout"])
@commands.guild_only()
async def mute(ctx, membro: discord.Member, duracao: str, *, motivo: str = "Não informado"):
    if not eh_dono(ctx):
        return
    delta = parse_duracao(duracao)
    if delta is None:
        return await ctx.send("⏱️ Duração inválida. Exemplos: `!mute @membro 30s`, `!mute @membro 15m`, `!mute @membro 2h` ou `!mute @membro 1d`.")
    if membro.id in (ctx.guild.owner_id, bot.user.id) or membro.top_role >= ctx.guild.me.top_role:
        return await ctx.send("❌ Não posso aplicar timeout nesse membro por causa da hierarquia do servidor.")
    try:
        await membro.timeout(delta, reason=f"{motivo} | Aplicado por {ctx.author}")
        embed = discord.Embed(
            title="🔇 Timeout aplicado",
            description=f"{membro.mention} ficará sem poder enviar mensagens ou participar de voz por **{formatar_duracao(delta)}**.",
            color=0xE67E22
        )
        embed.add_field(name="Motivo", value=motivo[:1024], inline=False)
        embed.set_footer(text=f"Aplicado por {ctx.author}")
        await ctx.send(embed=embed)
    except discord.Forbidden:
        await ctx.send("❌ Não tenho permissão para aplicar timeout nesse membro.")
    except discord.HTTPException as erro:
        await ctx.send(f"❌ O Discord recusou a ação: {erro}")


@bot.command(name="desmute", aliases=["unmute", "untimeout"])
@commands.guild_only()
async def desmute(ctx, membro: discord.Member):
    if not eh_dono(ctx):
        return
    try:
        await membro.timeout(None, reason=f"Timeout removido por {ctx.author}")
        await ctx.send(f"🔊 Timeout removido de {membro.mention}.")
    except discord.Forbidden:
        await ctx.send("❌ Não tenho permissão para remover o timeout desse membro.")


async def setup(bot):
    pass
