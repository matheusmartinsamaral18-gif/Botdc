"""Tarefas automáticas dos tickets: lembretes e alertas de atendimento."""
import time
import asyncio
import discord
from discord.ext import tasks

from config import (
    bot,
    TEMPO_ALERTA_TICKET,
)
from tickets.dados import (
    ler_dados_ticket,
    atualizar_dados_ticket,
    obter_responsaveis_ticket,
    limpar_estado_tickets_orfaos,
)


async def notificar_responsaveis_ticket(canal, dados):
    guild = canal.guild

    responsaveis = obter_responsaveis_ticket(guild)

    mensagem = (
        "🎫 **Ticket aguardando atendimento**\n"
        f"Servidor: **{guild.name}**\n"
        f"Ticket: **{canal.name}**\n"
        f"Autor: <@{dados['owner_id']}>\n"
        f"Canal: {canal.mention}\n\n"
        "Este ticket está aberto há 30 minutos "
        "e ainda não recebeu resposta de um responsável."
    )

    enviados = 0

    for responsavel in responsaveis:
        try:
            await responsavel.send(mensagem)
            enviados += 1
            await asyncio.sleep(0.3)

        except Exception:
            pass

    return enviados


async def autor_ja_enviou_mensagem(canal, dados):
    """
    Confere o histórico desde a abertura do ticket.
    Isso também protege contra reinícios do bot, quando o estado em memória
    ainda não tiver registrado a mensagem do autor.
    """
    owner_id = dados.get("owner_id")
    aberto_em = dados.get("aberto_em")

    if not owner_id or not aberto_em:
        return None

    try:
        async for mensagem in canal.history(limit=None, oldest_first=True):
            if mensagem.created_at.timestamp() < aberto_em:
                continue

            if mensagem.author.id == owner_id:
                return True

        return False

    except (discord.Forbidden, discord.HTTPException) as erro:
        print(f"Erro consultando mensagens do autor em {canal.name}: {erro}")
        return None


@tasks.loop(minutes=1)
async def verificar_primeira_mensagem_autor():
    """
    Envia um lembrete após 30 minutos se o autor ainda não explicou
    o motivo do ticket. O ticket permanece aberto até alguém fechá-lo
    manualmente pela equipe.
    """
    agora = int(time.time())

    try:
        limpar_estado_tickets_orfaos()
    except Exception as erro:
        print(f"Erro limpando estado de tickets: {erro}")

    for guild in bot.guilds:
        for canal in list(guild.text_channels):
            try:
                dados = ler_dados_ticket(canal)

                if not dados.get("owner_id"):
                    continue

                aberto_em = dados.get("aberto_em")
                if not aberto_em:
                    continue

                idade_ticket = agora - aberto_em
                if idade_ticket < 0:
                    continue

                # Se já existe registro positivo, não precisa consultar o histórico.
                autor_falou = bool(dados.get("autor_falou"))

                if not autor_falou:
                    resultado = await autor_ja_enviou_mensagem(canal, dados)

                    # None significa que não foi possível ler o histórico.
                    # Nesse caso, não envia o lembrete por segurança.
                    if resultado is None:
                        continue

                    if resultado:
                        await atualizar_dados_ticket(
                            canal,
                            autor_falou=True
                        )
                        autor_falou = True

                # Se o autor já falou, este novo sistema não faz mais nada.
                if autor_falou:
                    continue

                # Após 30 minutos: envia um único aviso ao autor.
                if idade_ticket >= 30 * 60 and not dados.get("aviso_abertura_enviado"):
                    try:
                        await canal.send(
                            content=(
                                f"<@{dados['owner_id']}> 👋\n\n"
                                "Percebemos que você abriu este ticket, mas ainda não enviou nenhuma "
                                "mensagem explicando o que precisa. Para que nossa equipe possa ajudar, "
                                "conte aqui o motivo do contato.\n\n"
                                "⏳ **Atenção:** o ticket permanecerá aberto até ser fechado "
                                "manualmente por um membro da equipe."
                            ),
                            allowed_mentions=discord.AllowedMentions(users=True)
                        )

                        await atualizar_dados_ticket(
                            canal,
                            aviso_abertura_enviado=True
                        )

                        print(f"⏰ Aviso de primeira mensagem enviado: {canal.name}")

                    except discord.HTTPException as erro:
                        print(f"Erro enviando aviso de primeira mensagem em {canal.name}: {erro}")

            except Exception as erro:
                print(f"Erro verificando primeira mensagem do ticket {canal.name}: {erro}")


@tasks.loop(minutes=1)
async def verificar_tickets_sem_resposta():
    for guild in bot.guilds:
        for canal in list(guild.text_channels):
            try:
                dados = ler_dados_ticket(canal)
                if not dados["owner_id"]:
                    continue

                # O alerta depende sempre da última mensagem humana do canal.
                ultima_mensagem_humana = None
                async for mensagem in canal.history(limit=30):
                    if not mensagem.author.bot:
                        ultima_mensagem_humana = mensagem
                        break

                if ultima_mensagem_humana is None:
                    continue

                if ultima_mensagem_humana.author.id != dados["owner_id"]:
                    continue

                mensagem_id = str(ultima_mensagem_humana.id)
                if dados.get("ultimo_alerta_msg") == mensagem_id:
                    continue

                tempo_sem_resposta = (
                    discord.utils.utcnow() - ultima_mensagem_humana.created_at
                ).total_seconds()
                if tempo_sem_resposta < TEMPO_ALERTA_TICKET:
                    continue

                # Salva o ID antes de notificar para impedir alertas duplicados.
                atualizado = await atualizar_dados_ticket(
                    canal,
                    ultimo_alerta_msg=mensagem_id,
                    alertado=True
                )
                if not atualizado:
                    continue

                enviados = await notificar_responsaveis_ticket(canal, dados)

                try:
                    await canal.send(
                        content=(
                            f"<@{dados['owner_id']}> ⏰\n\n"
                            "Sua última mensagem está aguardando uma resposta "
                            "da equipe há **30 minutos**. Já avisamos os "
                            "administradores e responsáveis pelo atendimento."
                        ),
                        allowed_mentions=discord.AllowedMentions(users=True)
                    )
                except Exception as erro:
                    print(f"Erro avisando autor do ticket: {erro}")

                print(
                    f"⏰ Alerta de ticket enviado: {canal.name} "
                    f"| Responsáveis notificados: {enviados}"
                )

            except Exception as erro:
                print(f"Erro verificando ticket {canal.name}: {erro}")


@verificar_primeira_mensagem_autor.before_loop
async def antes_verificar_primeira_mensagem_autor():
    await bot.wait_until_ready()


@verificar_tickets_sem_resposta.before_loop
async def antes_verificar_tickets():
    await bot.wait_until_ready()


async def setup(bot):
    if not verificar_primeira_mensagem_autor.is_running():
        verificar_primeira_mensagem_autor.start()

    if not verificar_tickets_sem_resposta.is_running():
        verificar_tickets_sem_resposta.start()
