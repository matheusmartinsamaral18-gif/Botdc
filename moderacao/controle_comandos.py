
"""
Controle dos comandos com "!":
- Apaga a mensagem do comando.
- Só o dono do servidor pode usar, exceto comandos públicos.
- Informa erros para facilitar a identificação de problemas.
- Mantém um único evento on_message.
"""

import discord

from discord.ext import commands

from config import bot


@bot.event
async def on_message(message):

    if message.author.bot or message.guild is None:
        return

    if not message.content.startswith("!"):
        return

    ctx = await bot.get_context(message)

    # Verifica se o comando foi reconhecido.
    if ctx.command is None:
        try:
            await message.delete()
        except discord.HTTPException:
            pass

        print(
            f"❌ Comando não reconhecido: "
            f"{message.content}"
        )
        return

    # Comandos públicos.
    if ctx.command.qualified_name in (
        "recursos",
        "callinfo"
    ):
        await bot.invoke(ctx)

        try:
            await message.delete()
        except discord.HTTPException:
            pass

        return

    # Restrição para o dono do servidor.
    if message.author.id != message.guild.owner_id:
        try:
            await message.delete()
        except discord.HTTPException:
            pass

        return

    # Executa o comando.
    await bot.invoke(ctx)

    # Apaga a mensagem depois da execução.
    try:
        await message.delete()
    except discord.HTTPException:
        pass


@bot.listen("on_command_error")
async def mostrar_erro_comando(ctx, erro):

    print(
        f"❌ Erro no comando "
        f"{ctx.command}: {type(erro).__name__}: {erro}"
    )

    try:
        if isinstance(
            erro,
            commands.CommandNotFound
        ):
            return

        if isinstance(
            erro,
            commands.CommandOnCooldown
        ):
            mensagem = "⏳ Esse comando está em cooldown."

        elif isinstance(
            erro,
            commands.MissingRequiredArgument
        ):
            mensagem = (
                "❌ Está faltando um argumento obrigatório "
                "nesse comando."
            )

        elif isinstance(
            erro,
            commands.BadArgument
        ):
            mensagem = (
                "❌ Não consegui identificar o canal ou "
                "algum argumento informado."
            )

        else:
            mensagem = (
                "❌ Ocorreu um erro ao executar o comando. "
                "Confira o Termux para ver os detalhes."
            )

        await ctx.send(mensagem)

    except discord.HTTPException:
        pass


async def setup(bot):
    pass
