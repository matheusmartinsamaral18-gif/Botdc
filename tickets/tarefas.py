
"""Tarefas automáticas dos tickets: lembretes e alertas de atendimento."""

import time
import asyncio
from datetime import timedelta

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
    """Confere se o autor já enviou alguma mensagem desde a abertura."""

    owner_id = dados.get("owner_id")
    aberto_em = dados.get("aberto_em")

    if not owner_id or not aberto_em:
        return None

    try:
        async for mensagem in canal.history(
            limit=None,
            oldest_first=True
        ):
            if mensagem.created_at.timestamp() < aberto_em:
                continue

            if mensagem.author.id == owner_id:
                return True

        return False

    except (discord.Forbidden, discord.HTTPException) as erro:
        print(
            f"Erro consultando mensagens do autor "
            f"em {canal.name}: {erro}"
        )
        return None


async def aplicar_timeout_ticket(canal, dados):
    """Aplica timeout de 3 dias após 1 hora sem mensagem do autor."""

    guild = canal.guild
    owner_id = dados["owner_id"]

    try:
        membro = guild.get_member(owner_id)

        if membro is None:
            try:
                membro = await guild.fetch_member(owner_id)

            except discord.NotFound:
                membro = None

            except discord.HTTPException as erro:
                print(
                    f"Erro buscando autor do ticket "
                    f"{canal.name}: {erro}"
                )
                return False

        timeout_aplicado = False
        motivo = ""

        if membro is None:
            motivo = (
                "Não foi possível aplicar o timeout porque "
                "o autor não está mais no servidor."
            )

        else:
            try:
                await membro.timeout(
                    timedelta(days=3),
                    reason=(
                        "Abriu um ticket e não enviou "
                        "nenhuma mensagem durante 1 hora."
                    )
                )

                timeout_aplicado = True
                motivo = "⛔ **Timeout de 3 dias aplicado com sucesso.**"

            except discord.Forbidden:
                motivo = (
                    "⚠️ Não foi possível aplicar o timeout. "
                    "Verifique a permissão **Moderar membros** "
                    "e a hierarquia de cargos do bot."
                )

            except discord.HTTPException as erro:
                motivo = (
                    f"⚠️ Erro ao aplicar o timeout: {erro}"
                )

        # Identifica os administradores e responsáveis pelo ticket.
        responsaveis = obter_responsaveis_ticket(guild)

        mencoes = [
            f"<@{responsavel.id}>"
            for responsavel in responsaveis
        ]

        mencoes_texto = (
            " ".join(mencoes)
            if mencoes
            else "Nenhum responsável encontrado."
        )

        if timeout_aplicado:
            mensagem = (
                f"⛔ <@{owner_id}>\n\n"
                "Você ficou **1 hora sem enviar nenhuma mensagem** "
                "após abrir este ticket.\n\n"
                f"{motivo}\n\n"
                "👮 **Atenção, administração!**\n"
                "O autor recebeu timeout de 3 dias por não "
                "informar o motivo da abertura do ticket.\n\n"
                "📌 O ticket continua aberto e pode ser "
                "fechado manualmente pela equipe."
                f"\n\n{mencoes_texto}"
            )
        else:
            mensagem = (
                f"⚠️ **Ticket sem primeira mensagem há 1 hora**\n\n"
                f"Autor: <@{owner_id}>\n"
                f"{motivo}\n\n"
                "📌 O ticket continua aberto e pode ser "
                "fechado manualmente pela equipe.\n\n"
                f"👮 **Responsáveis:** {mencoes_texto}"
            )

        permissoes_mencao = discord.AllowedMentions(
            users=[guild.get_member(r.id) for r in responsaveis
                   if guild.get_member(r.id)] +
                  ([membro] if membro is not None else [])
        )

        await canal.send(
            content=mensagem,
            allowed_mentions=permissoes_mencao
        )

        # Evita repetir a punição e o aviso.
        await atualizar_dados_ticket(
            canal,
            punicao_abertura_processada=True
        )

        print(
            f"⛔ Controle de primeira mensagem processado: "
            f"{canal.name} | Timeout: {timeout_aplicado}"
        )

        return True

    except discord.HTTPException as erro:
        print(
            f"Erro processando timeout do ticket "
            f"{canal.name}: {erro}"
        )
        return False


@tasks.loop(minutes=1)
async def verificar_primeira_mensagem_autor():
    """
    Após 1 hora sem mensagem do autor:
    - Aplica timeout de 3 dias.
    - Avisa os responsáveis dentro do ticket.
    - Mantém o ticket aberto para fechamento manual.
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

                # Já foi processado anteriormente.
                if dados.get("punicao_abertura_processada"):
                    continue

                autor_falou = bool(dados.get("autor_falou"))

                if not autor_falou:
                    resultado = await autor_ja_enviou_mensagem(
                        canal,
                        dados
                    )

                    # Não pune se não conseguiu consultar o histórico.
                    if resultado is None:
                        continue

                    if resultado:
                        await atualizar_dados_ticket(
                            canal,
                            autor_falou=True
                        )
                        autor_falou = True

                # Se o autor já falou, não recebe essa punição.
                if autor_falou:
                    continue

                # Uma hora sem mensagem: aplica timeout de 3 dias.
                if idade_ticket >= 60 * 60:
                    await aplicar_timeout_ticket(canal, dados)

            except Exception as erro:
                print(
                    f"Erro verificando primeira mensagem "
                    f"do ticket {canal.name}: {erro}"
                )


@tasks.loop(minutes=1)
async def verificar_tickets_sem_resposta():
    """Avisa a equipe quando o autor aguarda resposta por 30 minutos."""

    for guild in bot.guilds:
        for canal in list(guild.text_channels):
            try:
                dados = ler_dados_ticket(canal)

                if not dados["owner_id"]:
                    continue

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
                    discord.utils.utcnow()
                    - ultima_mensagem_humana.created_at
                ).total_seconds()

                if tempo_sem_resposta < TEMPO_ALERTA_TICKET:
                    continue

                atualizado = await atualizar_dados_ticket(
                    canal,
                    ultimo_alerta_msg=mensagem_id,
                    alertado=True
                )

                if not atualizado:
                    continue

                enviados = await notificar_responsaveis_ticket(
                    canal,
                    dados
                )

                try:
                    await canal.send(
                        content=(
                            f"<@{dados['owner_id']}> ⏰\n\n"
                            "Sua última mensagem está aguardando "
                            "uma resposta da equipe há **30 minutos**. "
                            "Já avisamos os administradores e "
                            "responsáveis pelo atendimento."
                        ),
                        allowed_mentions=discord.AllowedMentions(
                            users=True
                        )
                    )

                except Exception as erro:
                    print(
                        f"Erro avisando autor do ticket: {erro}"
                    )

                print(
                    f"⏰ Alerta de ticket enviado: {canal.name} "
                    f"| Responsáveis notificados: {enviados}"
                )

            except Exception as erro:
                print(
                    f"Erro verificando ticket "
                    f"{canal.name}: {erro}"
                )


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
