"""Anti-flood de menções: remove as últimas marcações e aplica timeout se insistir."""
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from config import bot
from core.permissoes import is_protegido
from core.logs import enviar_log

# Janela de contagem: 3 mensagens com menções em 15 segundos.
historico = defaultdict(lambda: deque())
avisados = {}  # (guild_id, user_id): timestamp do aviso
JANELA = 15
LIMITE = 3
TEMPO_REINCIDENCIA = 60


@bot.listen("on_message")
async def anti_flood_mencoes(message: discord.Message):
    if message.guild is None or message.author.bot:
        return
    if not message.mentions:
        return
    if (
        is_protegido(message.guild, message.author.id)
        or message.author.guild_permissions.administrator
        or message.author.guild_permissions.manage_messages
    ):
        return
    # Menções a cargos/@everyone não entram nesta regra.
    chave = (message.guild.id, message.author.id)
    agora = time.time()
    fila = historico[chave]
    while fila and agora - fila[0][0] > JANELA:
        fila.popleft()

    aviso_anterior = avisados.get(chave)
    if aviso_anterior and agora - aviso_anterior <= TEMPO_REINCIDENCIA:
        try:
            await message.delete()
        except discord.HTTPException:
            pass
        try:
            await message.author.timeout(
                timedelta(hours=1),
                reason="Anti-flood: continuou enviando menções após aviso"
            )
            await message.channel.send(
                f"🔇 {message.author.mention} recebeu timeout de **1 hora** por continuar floodando menções.",
                delete_after=12
            )
            await enviar_log(
                message.guild, "🔇 Anti-flood de menções",
                f"**Membro:** {message.author.mention} (`{message.author.id}`)\n"
                f"**Canal:** {message.channel.mention}\n"
                "**Ação:** timeout de 1 hora após reincidência.",
                cor=0xE67E22
            )
        except discord.Forbidden:
            await message.channel.send(
                f"⚠️ {message.author.mention}, pare de floodar menções. Não consegui aplicar o timeout por causa das permissões/hierarquia.",
                delete_after=12
            )
        avisados.pop(chave, None)
        fila.clear()
        return

    fila.append((agora, message.id))
    if len(fila) < LIMITE:
        return

    # Preserva a primeira mensagem e remove as duas marcações mais recentes.
    ids_remover = [item[1] for item in list(fila)[-2:]]
    removidas = 0
    for message_id in ids_remover:
        try:
            msg = await message.channel.fetch_message(message_id)
            await msg.delete()
            removidas += 1
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            continue

    avisados[chave] = agora
    fila.clear()
    await message.channel.send(
        f"⚠️ {message.author.mention}, evite **floodar marcações**. "
        f"Removi as {removidas} últimas mensagens com menções. "
        "Se continuar dentro de 1 minuto, você receberá timeout de 1 hora.",
        delete_after=15
    )
    await enviar_log(
        message.guild, "⚠️ Aviso de flood de menções",
        f"**Membro:** {message.author.mention} (`{message.author.id}`)\n"
        f"**Canal:** {message.channel.mention}\n"
        f"**Mensagens removidas:** {removidas}\n"
        "**Próxima ocorrência em até 1 minuto:** timeout de 1 hora.",
        cor=0xF1C40F
    )


async def setup(bot):
    pass
