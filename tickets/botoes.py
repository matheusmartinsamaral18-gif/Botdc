"""Botões do ticket: painel de abertura e botões dentro do ticket."""
import time
import asyncio

import discord

from config import ADM_CONFIANCA
from tickets.dados import (
    ler_dados_ticket,
    atualizar_dados_ticket,
    eh_responsavel_ticket,
    proximo_numero_ticket,
)
from tickets.assumir import processar_assumir
from tickets.painel_equipe import TicketStaffPanelView
from tickets.transcricao import fechar_ticket


class TicketCloseView(discord.ui.View):
    def __init__(self, assumido=False):
        super().__init__(timeout=None)

        # Com o ticket assumido, o botão público some. Outros admins
        # podem assumir por cima pelo "Ver painel".
        if assumido:
            self.remove_item(self.assumir_ticket_botao)

    @discord.ui.button(
        label="Assumir ticket",
        emoji="🙋",
        style=discord.ButtonStyle.primary,
        custom_id="ticket_assumir"
    )
    async def assumir_ticket_botao(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await processar_assumir(interaction)

    @discord.ui.button(
        label="Ver painel",
        emoji="⚙️",
        style=discord.ButtonStyle.secondary,
        custom_id="ticket_ver_painel"
    )
    async def ver_painel_ticket(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        canal = interaction.channel
        guild = interaction.guild
        if guild is None or not isinstance(canal, discord.TextChannel):
            return

        dados = ler_dados_ticket(canal)
        if not dados.get("owner_id"):
            await interaction.response.send_message(
                "Este canal não é um ticket válido.", ephemeral=True
            )
            return

        if not eh_responsavel_ticket(guild, interaction.user):
            await interaction.response.send_message(
                "Apenas a equipe pode abrir o painel de gerenciamento.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            "⚙️ **Painel de gerenciamento do ticket**\n"
            "Escolha uma ação abaixo. Este painel é visível somente para você.",
            view=TicketStaffPanelView(
                mostrar_assumir=(
                    dados.get("assumido_por") != interaction.user.id
                )
            ),
            ephemeral=True
        )

    @discord.ui.button(
        label="Fechar ticket",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="ticket_fechar"
    )
    async def fechar_ticket_botao(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        canal = interaction.channel
        guild = interaction.guild

        if guild is None or not isinstance(canal, discord.TextChannel):
            return

        dados = ler_dados_ticket(canal)

        if not dados["owner_id"]:
            await interaction.response.send_message(
                "Este canal não é um ticket válido.",
                ephemeral=True
            )
            return

        # Somente responsáveis/administradores podem fechar.
        if not eh_responsavel_ticket(guild, interaction.user):
            await interaction.response.send_message(
                "Apenas a equipe (administradores) pode fechar este ticket.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            "🔒 Ticket será fechado. Estou enviando a transcrição no privado.",
            ephemeral=True
        )

        try:
            await canal.send(
                f"🔒 Ticket fechado por {interaction.user.mention}. "
                "Estou enviando a transcrição no privado..."
            )
        except Exception as erro:
            print(f"Erro enviando aviso de fechamento: {erro}")

        await asyncio.sleep(2)

        await fechar_ticket(canal, interaction.user)


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Abrir ticket",
        emoji="🎫",
        style=discord.ButtonStyle.success,
        custom_id="ticket_abrir"
    )
    async def abrir_ticket(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if interaction.guild is None or not isinstance(interaction.channel, discord.TextChannel):
            return
        from tickets.categorias import CategoriaTicketView
        await interaction.response.send_message(
            "🎫 **Qual é o assunto do seu atendimento?**\n"
            "Selecione uma opção para abrir o ticket na categoria correta.",
            view=CategoriaTicketView(),
            ephemeral=True
        )
