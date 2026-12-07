"""
SISTEMA DE CALLS TEMPORÁRIAS

- !painelcall #canal -> envia painel
- Criação pública ou privada
- Limite digitado pelo usuário (1 a 99)
- Opção AFK: canal chamado AFK e sem limite
- AFK sempre pública, sem autorização
- Nome personalizado (opcional, exceto AFK)
- Pessoas autorizadas nas calls privadas
- Gerenciamento privado para o dono
- Adicionar pessoas a qualquer momento
- Alterar limite a qualquer momento
- Alternar entre pública e privada (exceto AFK)
- Dono possui prioridade
- Administradores também respeitam o limite
- Call vazia por 30 segundos -> é apagada
- !callinfo [@usuário] -> consulta tempo acumulado
- !liberar [@usuário] -> remove mute/deaf preso (admin)
- Histórico individual salvo separadamente em JSON
"""

import asyncio
import json
import os
import time

import discord
from discord.ext import commands, tasks

from config import MEU_ID, LOGS_CHANNEL_ID


# =====================================================
# CONFIGURAÇÕES
# =====================================================

CATEGORIA_CALLS_ID = None
TEMPO_VAZIA_SEG = 30
MAX_CONVIDADOS = 10
LIMITE_MAXIMO = 99

COR_PRINCIPAL = 0x57F287
COR_ALERTA = 0xED4245

PASTA_DADOS = os.path.dirname(__file__)
ARQUIVO = os.path.join(PASTA_DADOS, "dados_calls.json")
ARQUIVO_ESTATISTICAS = os.path.join(PASTA_DADOS, "dados_tempo_calls.json")


def nome_padrao(privada):
    return "Call Privada" if privada else "Call Pública"


def formatar_tempo(segundos):
    segundos = max(0, int(segundos))
    dias, resto = divmod(segundos, 86400)
    horas, resto = divmod(resto, 3600)
    minutos, segundos = divmod(resto, 60)

    partes = []
    if dias:
        partes.append(f"{dias}d")
    if horas:
        partes.append(f"{horas}h")
    if minutos:
        partes.append(f"{minutos}min")
    if segundos or not partes:
        partes.append(f"{segundos}s")

    return " ".join(partes)


# =====================================================
# PAINEL PRINCIPAL
# =====================================================

class PainelView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=None)
        self.cog = cog

    @discord.ui.button(
        label="Abrir call",
        style=discord.ButtonStyle.success,
        emoji="📞",
        custom_id="call:abrir"
    )
    async def abrir(self, interaction, button):
        existente = self.cog.call_do_dono(
            interaction.guild, interaction.user.id
        )

        if existente:
            return await interaction.response.send_message(
                f"⚠️ Você já possui uma call aberta: {existente.mention}",
                ephemeral=True
            )

        view = CriarCallView(self.cog, interaction.user.display_name)

        await interaction.response.send_message(
            embed=view.embed(),
            view=view,
            ephemeral=True
        )


# =====================================================
# MODAIS
# =====================================================

class NomeModal(discord.ui.Modal, title="Nome da call"):
    nome = discord.ui.TextInput(
        label="Nome personalizado",
        placeholder="Digite o nome da sua call",
        required=False,
        max_length=50
    )

    def __init__(self, view):
        super().__init__()
        self.view_ref = view

        if view.nome and not view.afk:
            self.nome.default = view.nome

    async def on_submit(self, interaction):
        if self.view_ref.afk:
            return await interaction.response.send_message(
                "⚠️ A opção AFK usa o nome fixo **AFK**.",
                ephemeral=True
            )

        self.view_ref.nome = self.nome.value.strip() or None
        self.view_ref.atualizar()

        await interaction.response.edit_message(
            embed=self.view_ref.embed(),
            view=self.view_ref
        )


class LimiteModal(discord.ui.Modal, title="Definir limite da call"):
    quantidade = discord.ui.TextInput(
        label="Quantidade de participantes",
        placeholder="Digite um número de 1 a 99",
        required=True,
        min_length=1,
        max_length=2
    )

    def __init__(self, view):
        super().__init__()
        self.view_ref = view

        if view.limite and not view.afk:
            self.quantidade.default = str(view.limite)

    async def on_submit(self, interaction):
        valor = self.quantidade.value.strip()

        if not valor.isdigit() or not 1 <= int(valor) <= LIMITE_MAXIMO:
            return await interaction.response.send_message(
                f"❌ Digite um número entre 1 e {LIMITE_MAXIMO}.",
                ephemeral=True
            )

        self.view_ref.limite = int(valor)
        self.view_ref.afk = False

        if self.view_ref.nome == "AFK":
            self.view_ref.nome = None

        self.view_ref.atualizar()

        await interaction.response.edit_message(
            embed=self.view_ref.embed(),
            view=self.view_ref
        )


class LimiteGerenciamentoModal(
    discord.ui.Modal,
    title="Alterar limite da call"
):
    quantidade = discord.ui.TextInput(
        label="Novo limite (0 para AFK/sem limite)",
        placeholder="Digite de 0 a 99",
        required=True,
        min_length=1,
        max_length=2
    )

    def __init__(self, cog, canal_id):
        super().__init__()
        self.cog = cog
        self.canal_id = canal_id

        dados = cog.calls.get(canal_id, {})
        self.quantidade.default = str(dados.get("limite", 0))

    async def on_submit(self, interaction):
        dados = self.cog.calls.get(self.canal_id)

        if not dados:
            return await interaction.response.send_message(
                "❌ Essa call não existe mais.",
                ephemeral=True
            )

        if interaction.user.id != dados.get("dono"):
            return await interaction.response.send_message(
                "❌ Somente o dono pode alterar o limite.",
                ephemeral=True
            )

        valor = self.quantidade.value.strip()

        if not valor.isdigit() or not 0 <= int(valor) <= LIMITE_MAXIMO:
            return await interaction.response.send_message(
                f"❌ Digite um número entre 0 e {LIMITE_MAXIMO}.",
                ephemeral=True
            )

        limite = int(valor)
        canal = interaction.guild.get_channel(self.canal_id)

        if canal is None:
            return await interaction.response.send_message(
                "❌ Call não encontrada.",
                ephemeral=True
            )

        # 0 transforma a call em AFK.
        # AFK é sempre pública e não exige autorização.
        if limite == 0:
            try:
                await canal.set_permissions(
                    interaction.guild.default_role,
                    view_channel=True,
                    connect=True
                )

                for uid in dados.get("permitidos", []):
                    membro = interaction.guild.get_member(uid)
                    if membro and membro.id != dados.get("dono"):
                        await canal.set_permissions(membro, overwrite=None)

                dono = interaction.guild.get_member(dados["dono"])
                if dono:
                    await canal.set_permissions(
                        dono,
                        view_channel=True,
                        connect=True,
                        speak=True
                    )

                await canal.edit(
                    user_limit=0,
                    name="📞 AFK",
                    reason="Call transformada em AFK"
                )

            except discord.HTTPException:
                return await interaction.response.send_message(
                    "❌ Não consegui transformar a call em AFK.",
                    ephemeral=True
                )

            dados["limite"] = 0
            dados["afk"] = True
            dados["privada"] = False
            dados["nome"] = "AFK"
            dados["permitidos"] = [dados["dono"]]

            self.cog.salvar()

            await interaction.response.send_message(
                "✅ Call transformada em **AFK**: pública e sem limite.",
                ephemeral=True
            )

            # Aplica AFK nos participantes que já estavam na sala.
            for membro in list(canal.members):
                await self.cog._forcar_afk(membro)

            return

        # Limite normal: deixa de ser AFK.
        # Se havia pessoas mutadas pelo modo AFK, libera todas
        # imediatamente ao transformar a sala em uma call normal.
        era_afk = self.cog.eh_call_afk(dados)

        novo_nome = (
            f"📞 {dados.get('nome')}"
            if dados.get("nome") and dados.get("nome") != "AFK"
            else f"📞 {nome_padrao(dados.get('privada', False))}"
        )

        try:
            await canal.edit(
                user_limit=limite,
                name=novo_nome[:100],
                reason="Limite alterado pelo dono da call"
            )
        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Não consegui alterar o limite.",
                ephemeral=True
            )

        dados["limite"] = limite
        dados["afk"] = False

        if dados.get("nome") == "AFK":
            dados["nome"] = None

        self.cog.salvar()

        if era_afk:
            for membro in list(canal.members):
                await self.cog._remover_afk(membro)

        await interaction.response.send_message(
            f"✅ Limite alterado para **{limite} pessoas**.",
            ephemeral=True
        )

        if len(canal.members) > limite:
            await self.cog.aplicar_limite(canal, dados)


# =====================================================
# TIPO DE CALL E BOTÕES DE CRIAÇÃO
# =====================================================

class BotaoTipo(discord.ui.Button):
    def __init__(self, privada):
        super().__init__(
            label="Privada" if privada else "Pública",
            emoji="🔒" if privada else "🌎",
            style=discord.ButtonStyle.secondary,
            row=0
        )
        self.privada = privada

    async def callback(self, interaction):
        view = self.view

        if view.afk:
            return await interaction.response.send_message(
                "⚠️ A call AFK é sempre pública.",
                ephemeral=True
            )

        view.privada = self.privada
        view.atualizar()

        await interaction.response.edit_message(
            embed=view.embed(),
            view=view
        )


class BotaoNome(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Nome",
            emoji="✏️",
            style=discord.ButtonStyle.secondary,
            row=0
        )

    async def callback(self, interaction):
        if self.view.afk:
            return await interaction.response.send_message(
                "⚠️ A call AFK usa o nome fixo **AFK**.",
                ephemeral=True
            )

        await interaction.response.send_modal(NomeModal(self.view))


class BotaoLimitePersonalizado(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Definir limite",
            emoji="👥",
            style=discord.ButtonStyle.primary,
            row=1
        )

    async def callback(self, interaction):
        await interaction.response.send_modal(LimiteModal(self.view))


class BotaoAFK(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Call AFK",
            emoji="💤",
            style=discord.ButtonStyle.secondary,
            row=1
        )

    async def callback(self, interaction):
        view = self.view

        view.afk = True
        view.limite = 0
        view.nome = "AFK"

        # AFK nunca é privada e não usa convidados.
        view.privada = False
        view.permitidos = []
        view.nomes_permitidos = []

        view.atualizar()

        await interaction.response.edit_message(
            embed=view.embed(),
            view=view
        )


class BotaoCriar(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Criar call",
            emoji="✅",
            style=discord.ButtonStyle.success,
            row=4
        )

    async def callback(self, interaction):
        view = self.view

        await interaction.response.defer()

        canal, ja_existia = await view.cog.criar_call(
            interaction,
            view.privada,
            view.limite,
            view.nome,
            view.permitidos,
            afk=view.afk
        )

        if canal is None:
            return await interaction.edit_original_response(
                content="❌ Não consegui criar sua call. Verifique as permissões do bot.",
                embed=None,
                view=None
            )

        if ja_existia:
            return await interaction.edit_original_response(
                content=f"⚠️ Você já possui uma call: {canal.mention}",
                embed=None,
                view=None
            )

        gerenciar = GerenciarCallView(
            view.cog,
            canal.id,
            interaction.user.id
        )

        view.cog.bot.add_view(gerenciar)

        embed = GerenciarCallView.embed_gerenciamento(
            view.cog,
            canal.id
        )

        await interaction.followup.send(
            content="⚙️ **Sua call foi criada! Gerencie sua sala por aqui:**",
            embed=embed,
            view=gerenciar,
            ephemeral=True
        )

        await interaction.edit_original_response(
            content=f"✅ Sua call foi criada: {canal.mention}",
            embed=None,
            view=None
        )


class BotaoCancelar(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Cancelar",
            emoji="✖️",
            style=discord.ButtonStyle.danger,
            row=4
        )

    async def callback(self, interaction):
        await interaction.response.edit_message(
            content="❌ Criação cancelada.",
            embed=None,
            view=None
        )


class BotaoLimpar(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="Limpar convidados",
            emoji="🧹",
            style=discord.ButtonStyle.secondary,
            row=4
        )

    async def callback(self, interaction):
        self.view.permitidos = []
        self.view.nomes_permitidos = []

        await interaction.response.edit_message(
            embed=self.view.embed(),
            view=self.view
        )


# =====================================================
# CONFIGURAÇÃO INICIAL
# =====================================================

class CriarCallView(discord.ui.View):
    def __init__(self, cog, dono_nome):
        super().__init__(timeout=300)

        self.cog = cog
        self.dono_nome = dono_nome
        self.privada = False
        self.limite = 4
        self.afk = False
        self.nome = None
        self.permitidos = []
        self.nomes_permitidos = []

        self.botoes_tipo = [
            BotaoTipo(False),
            BotaoTipo(True)
        ]

        self.botao_nome = BotaoNome()
        self.botao_limite = BotaoLimitePersonalizado()
        self.botao_afk = BotaoAFK()

        for botao in self.botoes_tipo:
            self.add_item(botao)

        self.add_item(self.botao_nome)
        self.add_item(self.botao_limite)
        self.add_item(self.botao_afk)
        self.add_item(BotaoCriar())
        self.add_item(BotaoCancelar())
        self.add_item(BotaoLimpar())

        self.atualizar()

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Adicionar pessoas autorizadas",
        min_values=1,
        max_values=MAX_CONVIDADOS,
        row=3
    )
    async def selecionar_permitidos(self, interaction, select):
        if self.afk:
            return await interaction.response.send_message(
                "⚠️ A call AFK não precisa de convidados autorizados.",
                ephemeral=True
            )

        selecionados = list(self.permitidos)
        nomes = list(self.nomes_permitidos)

        for usuario in select.values:
            membro = interaction.guild.get_member(usuario.id)

            if (
                membro is None
                or membro.bot
                or membro.id == interaction.user.id
            ):
                continue

            if membro.id not in selecionados:
                selecionados.append(membro.id)
                nomes.append(membro.display_name)

        self.permitidos = selecionados[:MAX_CONVIDADOS]
        self.nomes_permitidos = nomes[:MAX_CONVIDADOS]

        await interaction.response.edit_message(
            embed=self.embed(),
            view=self
        )

    def atualizar(self):
        for botao in self.botoes_tipo:
            botao.style = (
                discord.ButtonStyle.primary
                if botao.privada == self.privada
                else discord.ButtonStyle.secondary
            )
            botao.disabled = self.afk and botao.privada

        self.botao_limite.style = (
            discord.ButtonStyle.primary
            if not self.afk
            else discord.ButtonStyle.secondary
        )

        self.botao_afk.style = (
            discord.ButtonStyle.primary
            if self.afk
            else discord.ButtonStyle.secondary
        )

        self.botao_nome.disabled = self.afk
        self.botao_nome.style = (
            discord.ButtonStyle.primary
            if self.nome and not self.afk
            else discord.ButtonStyle.secondary
        )

    def embed(self):
        e = discord.Embed(
            title="📞 Criar sua call",
            description="Personalize sua sala antes de criar.",
            color=COR_PRINCIPAL
        )

        e.add_field(
            name="🔐 Tipo",
            value="💤 AFK pública" if self.afk else (
                "🔒 Privada" if self.privada else "🌎 Pública"
            ),
            inline=True
        )

        limite_texto = (
            "💤 Sem limite (AFK)"
            if self.afk
            else f"{self.limite} pessoas"
        )

        e.add_field(
            name="👥 Limite",
            value=limite_texto,
            inline=True
        )

        e.add_field(
            name="✏️ Nome da sala",
            value="AFK" if self.afk else (
                self.nome or nome_padrao(self.privada)
            ),
            inline=False
        )

        e.add_field(
            name=f"🔑 Pessoas autorizadas ({len(self.permitidos)})",
            value=(
                "Não é necessário autorizar pessoas na AFK."
                if self.afk
                else ", ".join(self.nomes_permitidos) or "Nenhuma selecionada"
            ),
            inline=False
        )

        e.set_footer(
            text="Defina um número personalizado ou escolha Call AFK."
        )

        return e


# =====================================================
# GERENCIAMENTO DA CALL
# =====================================================

class GerenciarCallView(discord.ui.View):
    def __init__(self, cog, canal_id, dono_id):
        super().__init__(timeout=None)

        self.cog = cog
        self.canal_id = canal_id
        self.dono_id = dono_id

        dados = cog.calls.get(canal_id, {})
        privada = dados.get("privada", False)
        afk = cog.eh_call_afk(dados)

        adicionar = discord.ui.Button(
            label="Adicionar pessoas",
            emoji="➕",
            style=discord.ButtonStyle.success,
            custom_id=f"call:gerenciar:{canal_id}:adicionar",
            disabled=afk
        )

        limite = discord.ui.Button(
            label="Alterar limite",
            emoji="👥",
            style=discord.ButtonStyle.primary,
            custom_id=f"call:gerenciar:{canal_id}:limite"
        )

        tipo = discord.ui.Button(
            label="Tornar pública" if privada else "Tornar privada",
            emoji="🌎" if privada else "🔒",
            style=discord.ButtonStyle.secondary,
            custom_id=f"call:gerenciar:{canal_id}:tipo",
            disabled=afk
        )

        adicionar.callback = self.adicionar_callback
        limite.callback = self.limite_callback
        tipo.callback = self.tipo_callback

        self.add_item(adicionar)
        self.add_item(limite)
        self.add_item(tipo)

        self.botao_tipo = tipo
        self.botao_adicionar = adicionar

    @staticmethod
    def embed_gerenciamento(cog, canal_id):
        dados = cog.calls.get(canal_id)

        embed = discord.Embed(
            title="⚙️ Gerenciar sua call",
            color=COR_PRINCIPAL
        )

        if not dados:
            embed.description = "Esta call não está mais disponível."
            return embed

        canal = cog.bot.get_channel(canal_id)
        criada_em = dados.get("criada_em", time.time())
        timestamp = int(criada_em)

        limite = (
            "Sem limite (AFK)"
            if cog.eh_call_afk(dados)
            else f"{dados.get('limite')} pessoas"
        )

        tipo = (
            "AFK pública"
            if cog.eh_call_afk(dados)
            else "Privada" if dados.get("privada") else "Pública"
        )

        embed.description = (
            f"🎙️ **Sala:** {canal.mention if canal else 'Indisponível'}\n"
            f"🔐 **Tipo:** {tipo}\n"
            f"👥 **Limite:** {limite}\n"
            f"🟢 **Criada:** <t:{timestamp}:R>\n\n"
            "Use os botões abaixo para modificar sua sala."
        )

        return embed

    async def verificar(self, interaction):
        dados = self.cog.calls.get(self.canal_id)

        if not dados:
            await interaction.response.send_message(
                "❌ Essa call não existe mais.",
                ephemeral=True
            )
            return None

        if interaction.user.id != dados.get("dono"):
            await interaction.response.send_message(
                "❌ Somente o dono da call pode gerenciá-la.",
                ephemeral=True
            )
            return None

        canal = interaction.guild.get_channel(self.canal_id)

        if canal is None:
            await interaction.response.send_message(
                "❌ A call não foi encontrada.",
                ephemeral=True
            )
            return None

        return canal, dados

    async def adicionar_callback(self, interaction):
        resultado = await self.verificar(interaction)

        if not resultado:
            return

        if self.cog.eh_call_afk(resultado[1]):
            return await interaction.response.send_message(
                "⚠️ A call AFK não precisa de convidados autorizados.",
                ephemeral=True
            )

        view = AdicionarPessoasView(
            self.cog,
            self.canal_id,
            self.dono_id
        )

        await interaction.response.send_message(
            content="Selecione as pessoas que deseja liberar:",
            view=view,
            ephemeral=True
        )

    async def limite_callback(self, interaction):
        resultado = await self.verificar(interaction)

        if not resultado:
            return

        await interaction.response.send_modal(
            LimiteGerenciamentoModal(self.cog, self.canal_id)
        )

    async def tipo_callback(self, interaction):
        resultado = await self.verificar(interaction)

        if not resultado:
            return

        canal, dados = resultado

        if self.cog.eh_call_afk(dados):
            return await interaction.response.send_message(
                "⚠️ A call AFK é sempre pública e não exige autorização.",
                ephemeral=True
            )

        guild = interaction.guild
        nova_privacidade = not dados.get("privada", False)

        try:
            if nova_privacidade:
                await canal.set_permissions(
                    guild.default_role,
                    view_channel=True,
                    connect=False
                )

                dono = guild.get_member(dados["dono"])

                if dono:
                    await canal.set_permissions(
                        dono,
                        view_channel=True,
                        connect=True,
                        speak=True
                    )

                for uid in dados.get("permitidos", []):
                    membro = guild.get_member(uid)

                    if membro and not membro.bot:
                        await canal.set_permissions(
                            membro,
                            view_channel=True,
                            connect=True,
                            speak=True
                        )

            else:
                await canal.set_permissions(
                    guild.default_role,
                    view_channel=True,
                    connect=True
                )

                for uid in dados.get("permitidos", []):
                    membro = guild.get_member(uid)

                    if membro:
                        await canal.set_permissions(
                            membro,
                            overwrite=None
                        )

                dono = guild.get_member(dados["dono"])

                if dono:
                    await canal.set_permissions(
                        dono,
                        view_channel=True,
                        connect=True,
                        speak=True
                    )

        except discord.Forbidden:
            return await interaction.response.send_message(
                "❌ Não tenho permissão para alterar a privacidade da call.",
                ephemeral=True
            )

        except discord.HTTPException:
            return await interaction.response.send_message(
                "❌ Ocorreu um erro ao alterar a privacidade.",
                ephemeral=True
            )

        dados["privada"] = nova_privacidade

        if not dados.get("nome"):
            novo_nome = f"📞 {nome_padrao(nova_privacidade)}"
        else:
            novo_nome = f"📞 {dados['nome']}"

        try:
            await canal.edit(
                name=novo_nome[:100],
                reason="Tipo da call alterado pelo dono"
            )
        except discord.HTTPException:
            pass

        self.cog.salvar()

        self.botao_tipo.label = (
            "Tornar pública" if nova_privacidade else "Tornar privada"
        )
        self.botao_tipo.emoji = "🌎" if nova_privacidade else "🔒"

        await interaction.response.edit_message(
            embed=self.embed_gerenciamento(self.cog, self.canal_id),
            view=self
        )


# =====================================================
# ADICIONAR PESSOAS DEPOIS DA CRIAÇÃO
# =====================================================

class AdicionarPessoasView(discord.ui.View):
    def __init__(self, cog, canal_id, dono_id):
        super().__init__(timeout=180)

        self.cog = cog
        self.canal_id = canal_id
        self.dono_id = dono_id

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Selecione quem poderá entrar",
        min_values=1,
        max_values=MAX_CONVIDADOS
    )
    async def selecionar(self, interaction, select):
        dados = self.cog.calls.get(self.canal_id)

        if not dados:
            return await interaction.response.send_message(
                "❌ Essa call não existe mais.",
                ephemeral=True
            )

        if self.cog.eh_call_afk(dados):
            return await interaction.response.send_message(
                "⚠️ A call AFK não precisa de convidados autorizados.",
                ephemeral=True
            )

        if interaction.user.id != dados.get("dono"):
            return await interaction.response.send_message(
                "❌ Somente o dono pode adicionar pessoas.",
                ephemeral=True
            )

        canal = interaction.guild.get_channel(self.canal_id)

        if canal is None:
            return await interaction.response.send_message(
                "❌ Call não encontrada.",
                ephemeral=True
            )

        adicionados = []
        permitidos = dados.setdefault(
            "permitidos",
            [self.dono_id]
        )

        for usuario in select.values:
            membro = interaction.guild.get_member(usuario.id)

            if (
                membro is None
                or membro.bot
                or membro.id == self.dono_id
            ):
                continue

            if membro.id not in permitidos:
                permitidos.append(membro.id)

            if dados.get("privada", False):
                try:
                    await canal.set_permissions(
                        membro,
                        view_channel=True,
                        connect=True,
                        speak=True
                    )
                except discord.HTTPException:
                    continue

            adicionados.append(membro.mention)

        self.cog.salvar()

        if adicionados:
            await interaction.response.edit_message(
                content="✅ **Pessoas adicionadas:**\n"
                        + "\n".join(adicionados),
                view=None
            )
        else:
            await interaction.response.edit_message(
                content="⚠️ Nenhuma pessoa nova foi adicionada.",
                view=None
            )


# =====================================================
# COG PRINCIPAL
# =====================================================

class CallCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.calls = {}
        self.locks = {}
        self.estatisticas = {"usuarios": {}}

        # IDs de quem foi mutado/ensurdecido PELO MODO AFK.
        # Fica salvo em disco porque o mute de servidor do Discord
        # persiste mesmo se a pessoa sair da call, e o bot só consegue
        # remover o mute quando a pessoa está conectada em alguma call.
        self.afk_mutados = set()

    async def cog_load(self):
        self.carregar()
        self.carregar_estatisticas()

        self.bot.add_view(PainelView(self))

        for cid, dados in self.calls.items():
            self.locks.setdefault(cid, asyncio.Lock())
            self.bot.add_view(
                GerenciarCallView(self, cid, dados["dono"])
            )

        self.limpeza.start()

    async def cog_unload(self):
        self.limpeza.cancel()

    # =================================================
    # PERSISTÊNCIA DAS CALLS
    # =================================================

    @staticmethod
    def eh_call_afk(dados):
        """
        AFK só é reconhecida quando os três marcadores conferem.
        Limite zero sozinho NUNCA transforma uma call normal em AFK.
        """
        if not isinstance(dados, dict):
            return False

        try:
            limite = int(dados.get("limite", -1))
        except (TypeError, ValueError):
            return False

        return (
            dados.get("afk") is True
            and dados.get("nome") == "AFK"
            and limite == 0
        )

    def _canal_eh_afk(self, canal):
        """True se o canal é uma call AFK temporária válida."""
        if canal is None:
            return False

        return self.eh_call_afk(self.calls.get(canal.id))

    def carregar(self):
        try:
            with open(ARQUIVO, "r", encoding="utf-8") as f:
                bruto = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.calls = {}
            return

        extras = []

        if isinstance(bruto, dict) and "calls" in bruto:
            extras = bruto.get("afk_mutados", [])
            bruto = bruto.get("calls", {})

        self.afk_mutados = {
            int(x) for x in extras
            if str(x).isdigit()
        }

        if not isinstance(bruto, dict):
            self.calls = {}
            return

        self.calls = {
            int(k): v for k, v in bruto.items()
            if isinstance(v, dict)
        }

        for dados in self.calls.values():
            dados.setdefault("ordem", [])
            dados.setdefault("permitidos", [])
            dados.setdefault("vazia_desde", time.time())
            dados.setdefault("nome", None)
            dados.setdefault("criada_em", time.time())

            # IMPORTANTE:
            # Não deduzir AFK pelo limite. Calls normais antigas
            # podem não ter a chave "afk" no JSON.
            dados.setdefault("afk", False)

            # Só preserva AFK quando os marcadores específicos
            # da modalidade estiverem todos presentes.
            if self.eh_call_afk(dados):
                dados["limite"] = 0
                dados["privada"] = False
                dados["nome"] = "AFK"
                dados["permitidos"] = [dados.get("dono")]
            else:
                dados["afk"] = False

    def salvar(self):
        try:
            with open(ARQUIVO, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "calls": {
                            str(k): v
                            for k, v in self.calls.items()
                        },
                        "afk_mutados": sorted(self.afk_mutados)
                    },
                    f,
                    ensure_ascii=False,
                    indent=4
                )
        except OSError as erro:
            print(f"Erro salvando calls: {erro}")

    # =================================================
    # PERSISTÊNCIA DAS ESTATÍSTICAS
    # =================================================

    def carregar_estatisticas(self):
        try:
            with open(
                ARQUIVO_ESTATISTICAS,
                "r",
                encoding="utf-8"
            ) as f:
                dados = json.load(f)

            self.estatisticas = (
                dados
                if isinstance(dados, dict)
                else {"usuarios": {}}
            )

        except (FileNotFoundError, json.JSONDecodeError):
            self.estatisticas = {"usuarios": {}}

        self.estatisticas.setdefault("usuarios", {})

    def salvar_estatisticas(self):
        try:
            with open(
                ARQUIVO_ESTATISTICAS,
                "w",
                encoding="utf-8"
            ) as f:
                json.dump(
                    self.estatisticas,
                    f,
                    ensure_ascii=False,
                    indent=4
                )
        except OSError as erro:
            print(f"Erro salvando estatísticas de calls: {erro}")

    def _dados_usuario(self, user_id):
        usuarios = self.estatisticas.setdefault("usuarios", {})
        chave = str(user_id)

        if chave not in usuarios:
            usuarios[chave] = {
                "tempo_total": 0,
                "entradas": 0,
                "ultima_sessao": 0,
                "ultima_entrada": None,
                "ativo_desde": None,
                "canal_id": None
            }

        dados = usuarios[chave]

        dados.setdefault("tempo_total", 0)
        dados.setdefault("entradas", 0)
        dados.setdefault("ultima_sessao", 0)
        dados.setdefault("ultima_entrada", None)
        dados.setdefault("ativo_desde", None)
        dados.setdefault("canal_id", None)

        return dados

    def _iniciar_sessao(self, member, canal):
        if member.bot:
            return

        dados = self._dados_usuario(member.id)

        if dados.get("ativo_desde") is not None:
            if int(dados.get("canal_id") or 0) == canal.id:
                return

            self._finalizar_sessao(member.id)

        agora = time.time()

        dados["ativo_desde"] = agora
        dados["canal_id"] = canal.id
        dados["ultima_entrada"] = agora

        self.salvar_estatisticas()

    def _finalizar_sessao(self, user_id, instante_final=None):
        dados = self._dados_usuario(user_id)
        inicio = dados.get("ativo_desde")

        if inicio is None:
            return

        fim = (
            instante_final
            if instante_final is not None
            else time.time()
        )

        duracao = max(
            0,
            int(fim - float(inicio))
        )

        dados["tempo_total"] = (
            int(dados.get("tempo_total", 0)) + duracao
        )

        dados["entradas"] = (
            int(dados.get("entradas", 0)) + 1
        )

        dados["ultima_sessao"] = duracao
        dados["ativo_desde"] = None
        dados["canal_id"] = None

        self.salvar_estatisticas()

    def _tempo_total_usuario(self, user_id):
        dados = self._dados_usuario(user_id)

        total = int(dados.get("tempo_total", 0))
        inicio = dados.get("ativo_desde")

        if inicio is not None:
            total += max(
                0,
                int(time.time() - float(inicio))
            )

        return total

    async def _reconciliar_sessoes(self):
        agora = time.time()

        for chave, dados in self.estatisticas.get(
            "usuarios", {}
        ).items():

            inicio = dados.get("ativo_desde")

            if inicio is None:
                continue

            user_id = int(chave)
            canal_id = dados.get("canal_id")

            membro_encontrado = None
            canal_encontrado = None

            for guild in self.bot.guilds:
                membro = guild.get_member(user_id)

                if membro:
                    membro_encontrado = membro
                    break

            if (
                membro_encontrado
                and membro_encontrado.voice
            ):
                canal_atual = membro_encontrado.voice.channel

                if (
                    canal_atual
                    and canal_atual.id in self.calls
                ):
                    canal_encontrado = canal_atual

            if (
                canal_encontrado
                and canal_encontrado.id == int(canal_id or 0)
            ):
                duracao = max(
                    0,
                    int(agora - float(inicio))
                )

                dados["tempo_total"] = (
                    int(dados.get("tempo_total", 0))
                    + duracao
                )

                dados["ativo_desde"] = agora

            else:
                duracao = max(
                    0,
                    int(agora - float(inicio))
                )

                dados["tempo_total"] = (
                    int(dados.get("tempo_total", 0))
                    + duracao
                )

                dados["entradas"] = (
                    int(dados.get("entradas", 0)) + 1
                )

                dados["ultima_sessao"] = duracao
                dados["ativo_desde"] = None
                dados["canal_id"] = None

        self.salvar_estatisticas()

        for guild in self.bot.guilds:
            for canal in guild.voice_channels:
                if canal.id not in self.calls:
                    continue

                for membro in canal.members:
                    self._iniciar_sessao(membro, canal)

    async def _log(self, texto=None, embed=None):
        canal = self.bot.get_channel(LOGS_CHANNEL_ID)

        if canal:
            try:
                await canal.send(
                    content=texto,
                    embed=embed
                )
            except discord.HTTPException:
                pass

    def call_do_dono(self, guild, dono_id):
        for cid, dados in self.calls.items():
            if dados["dono"] == dono_id:
                canal = guild.get_channel(cid)

                if canal:
                    return canal

        return None

    # =================================================
    # COMANDO DE INFORMAÇÕES
    # =================================================

    @commands.command(
        name="callinfo",
        aliases=["infocall", "tempocall"]
    )
    async def callinfo(self, ctx, membro: discord.Member = None):
        membro = membro or ctx.author

        dados = self._dados_usuario(membro.id)
        tempo_total = self._tempo_total_usuario(membro.id)

        entradas = int(dados.get("entradas", 0))
        ultima_sessao = int(dados.get("ultima_sessao", 0))
        ativo_desde = dados.get("ativo_desde")

        embed = discord.Embed(
            title="📊 Estatísticas de call",
            color=COR_PRINCIPAL
        )

        embed.set_thumbnail(
            url=membro.display_avatar.url
        )

        embed.description = (
            f"**Usuário:** {membro.mention}\n\n"
            f"🟢 **Tempo total em calls:** "
            f"{formatar_tempo(tempo_total)}\n"
            f"📞 **Sessões finalizadas:** {entradas}\n"
            f"⏱️ **Última sessão:** "
            f"{formatar_tempo(ultima_sessao)}"
        )

        if membro.voice and membro.voice.channel:
            canal_atual = membro.voice.channel

            if (
                ativo_desde is not None
                and int(dados.get("canal_id") or 0) == canal_atual.id
            ):
                tempo_atual = max(
                    0,
                    int(time.time() - float(ativo_desde))
                )

                estado = (
                    f"🟢 Conectado em {canal_atual.mention}\n"
                    f"⏱️ Nesta call há "
                    f"**{formatar_tempo(tempo_atual)}**."
                )

            elif canal_atual.id in self.calls:
                estado = (
                    f"🟢 Conectado em {canal_atual.mention}\n"
                    "A contagem desta sessão ainda não foi iniciada."
                )

            else:
                estado = (
                    f"🟢 Conectado em {canal_atual.mention}\n"
                    "Esta não é uma call temporária deste bot."
                )

            embed.add_field(
                name="📍 Status atual",
                value=estado,
                inline=False
            )

        else:
            embed.add_field(
                name="📍 Status atual",
                value="📞 Status atual: Não está em nenhuma call no momento.",
                inline=False
            )

        embed.set_footer(
            text="Contagem referente às calls temporárias deste bot."
        )

        await ctx.send(embed=embed)

    # =================================================
    # LIBERAR MUTE/DEAF PRESO
    # =================================================

    @commands.command(name="liberar", aliases=["desmutar"])
    async def liberar(self, ctx, membro: discord.Member = None):
        """Remove mute/deaf de servidor. Entre em uma call antes de usar."""
        if not (
            ctx.author.guild_permissions.administrator
            or ctx.author.id == MEU_ID
        ):
            return await ctx.send(
                "❌ Você não tem permissão para isso."
            )

        membro = membro or ctx.author

        if membro.voice is None or membro.voice.channel is None:
            return await ctx.send(
                f"⚠️ {membro.mention} precisa estar em uma call "
                "para eu conseguir liberar o áudio."
            )

        try:
            await membro.edit(
                mute=False,
                deafen=False,
                reason=f"Liberado manualmente por {ctx.author}"
            )
        except discord.HTTPException:
            return await ctx.send(
                "❌ Não consegui liberar. Verifique as permissões "
                "do bot (**Mutar membros** e **Ensurdecer membros**)."
            )

        self.afk_mutados.discard(membro.id)
        self.salvar()

        await ctx.send(f"✅ Áudio de {membro.mention} liberado.")

    # =================================================
    # PAINEL PRINCIPAL
    # =================================================

    @commands.command(name="painelcall")
    async def painelcall(self, ctx, canal: discord.TextChannel = None):
        if not (
            ctx.author.guild_permissions.administrator
            or ctx.author.id == MEU_ID
        ):
            return await ctx.send(
                "❌ Você não tem permissão para isso."
            )

        if canal is None:
            return await ctx.send(
                "Use: `!painelcall #canal`"
            )

        embed = discord.Embed(
            title="🎙️ CALLS TEMPORÁRIAS",
            description=(
                "Crie sua própria sala de voz e personalize as configurações!\n\n"
                "🌎 Escolha entre call pública ou privada.\n"
                "👥 Digite o limite de participantes ou escolha uma call AFK.\n"
                "⚙️ Gerencie sua sala sempre que precisar.\n\n"
                "**📞 Clique abaixo para começar!**"
            ),
            color=COR_PRINCIPAL
        )

        if ctx.guild.icon:
            embed.set_thumbnail(
                url=ctx.guild.icon.url
            )

        await canal.send(
            embed=embed,
            view=PainelView(self)
        )

        await ctx.send(
            f"✅ Painel enviado em {canal.mention}!"
        )

    # =================================================
    # CRIAR CALL
    # =================================================

    async def criar_call(
        self,
        interaction,
        privada,
        limite,
        nome=None,
        permitidos=None,
        afk=False
    ):
        guild = interaction.guild
        dono = interaction.user

        existente = self.call_do_dono(
            guild,
            dono.id
        )

        if existente:
            return existente, True

        # AFK sempre pública, ilimitada e sem convidados.
        if afk:
            limite = 0
            nome = "AFK"
            privada = False
            permitidos = []

        else:
            if (
                not isinstance(limite, int)
                or not 1 <= limite <= LIMITE_MAXIMO
            ):
                return None, False

        categoria = (
            guild.get_channel(CATEGORIA_CALLS_ID)
            if CATEGORIA_CALLS_ID
            else interaction.channel.category
        )

        overwrites = {
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                connect=True,
                move_members=True,
                manage_channels=True
            ),

            dono: discord.PermissionOverwrite(
                view_channel=True,
                connect=True,
                speak=True
            ),

            guild.default_role: discord.PermissionOverwrite(
                view_channel=True,
                connect=not privada
            )
        }

        permitidos = permitidos or []

        if privada:
            for uid in permitidos:
                membro = guild.get_member(uid)

                if membro and not membro.bot:
                    overwrites[membro] = (
                        discord.PermissionOverwrite(
                            view_channel=True,
                            connect=True,
                            speak=True
                        )
                    )

        nome_canal = (
            "📞 AFK"
            if afk
            else (
                f"📞 {nome}"
                if nome
                else f"📞 {nome_padrao(privada)}"
            )
        )

        try:
            canal = await guild.create_voice_channel(
                name=nome_canal[:100],
                category=categoria,
                user_limit=limite,
                overwrites=overwrites,
                reason=f"Call criada por {dono}"
            )

        except (discord.Forbidden, discord.HTTPException):
            return None, False

        self.calls[canal.id] = {
            "dono": dono.id,
            "limite": limite,
            "privada": privada,
            "nome": nome,
            "afk": afk,
            "permitidos": list(
                set([dono.id] + permitidos)
            ),
            "ordem": [],
            "vazia_desde": time.time(),
            "criada_em": time.time()
        }

        self.locks[canal.id] = asyncio.Lock()
        self.salvar()

        if dono.voice:
            try:
                await dono.move_to(canal)
            except (discord.Forbidden, discord.HTTPException):
                pass

        return canal, False

    # =================================================
    # MONITORAMENTO DE VOZ
    # =================================================

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member,
        before,
        after
    ):
        if member.bot:
            return

        # -------------------------------------------------
        # CORREÇÃO DO MUTE PRESO
        #
        # O mute de servidor do Discord continua valendo mesmo
        # se a pessoa sair da AFK desconectando. Então:
        #  1) ao sair de uma AFK, a pessoa é marcada como "mutada
        #     pela AFK" (caso ainda não estivesse);
        #  2) assim que ela estiver conectada em QUALQUER canal
        #     que não seja AFK (call temporária comum ou canal
        #     normal do servidor), o mute/deaf é removido.
        # -------------------------------------------------
        if (
            before.channel != after.channel
            and before.channel is not None
            and self._canal_eh_afk(before.channel)
        ):
            if member.id not in self.afk_mutados:
                self.afk_mutados.add(member.id)
                self.salvar()

        if (
            after.channel is not None
            and member.id in self.afk_mutados
            and not self._canal_eh_afk(after.channel)
        ):
            await self._remover_afk(member)

        # Mudanças dentro da mesma call:
        # somente a AFK pode reaplicar mute/deaf.
        if before.channel == after.channel:
            if (
                after.channel
                and after.channel.id in self.calls
            ):
                dados = self.calls[after.channel.id]

                if (
                    self.eh_call_afk(dados)
                    and (not after.mute or not after.deaf)
                ):
                    await self._forcar_afk(member)

            return

        # Saiu de uma call temporária.
        if (
            before.channel
            and before.channel.id in self.calls
        ):
            dados = self.calls[before.channel.id]

            self._finalizar_sessao(member.id)

            ordem = dados.setdefault("ordem", [])

            if member.id in ordem:
                ordem.remove(member.id)

            if not before.channel.members:
                dados["vazia_desde"] = time.time()

            self.salvar()

        # Entrou em uma call temporária.
        if (
            after.channel
            and after.channel.id in self.calls
        ):
            dados = self.calls[after.channel.id]

            dados["vazia_desde"] = None

            ordem = dados.setdefault("ordem", [])

            if member.id in ordem:
                ordem.remove(member.id)

            ordem.append(member.id)

            self._iniciar_sessao(
                member,
                after.channel
            )

            self.salvar()

            await self._verificar_entrada(
                member,
                after.channel
            )

    # =================================================
    # PROTEÇÃO E LIMITE
    # =================================================

    async def aplicar_limite(self, canal, dados):
        limite = int(
            dados.get(
                "limite",
                canal.user_limit or 0
            )
        )

        if limite <= 0 or len(canal.members) <= limite:
            return

        dono_id = dados.get("dono")

        candidatos = [
            pessoa
            for pessoa in canal.members
            if pessoa.id != dono_id and not pessoa.bot
        ]

        ordem = dados.setdefault("ordem", [])

        candidatos.sort(
            key=lambda pessoa: (
                ordem.index(pessoa.id)
                if pessoa.id in ordem
                else -1
            ),
            reverse=True
        )

        excesso = len(canal.members) - limite

        for pessoa in candidatos[:excesso]:
            try:
                await pessoa.move_to(
                    None,
                    reason=(
                        f"Limite de {limite} pessoas ultrapassado"
                    )
                )

                if pessoa.id in ordem:
                    ordem.remove(pessoa.id)

                await self._log(
                    texto=(
                        f"👥 {pessoa.mention} foi desconectado "
                        f"de {canal.mention} pelo limite de pessoas."
                    )
                )

            except discord.HTTPException:
                await self._log(
                    texto=(
                        f"⚠️ Não consegui desconectar {pessoa.mention}."
                    )
                )

        self.salvar()

    # =================================================
    # MUTE E DEAF EXCLUSIVOS DA AFK
    # =================================================

    async def _forcar_afk(self, member):
        """
        Aplica mute e deaf do servidor somente na call AFK.
        A checagem é feita novamente imediatamente antes do mute.
        """

        if member.bot or member.voice is None:
            return

        canal = member.voice.channel

        if canal is None:
            return

        dados = self.calls.get(canal.id)

        # Trava de segurança: nome, flag e limite precisam confirmar AFK.
        if not self.eh_call_afk(dados):
            return

        # Registra ANTES de editar: se algo falhar no meio do caminho,
        # a pessoa ainda será liberada ao entrar em outra call.
        if member.id not in self.afk_mutados:
            self.afk_mutados.add(member.id)
            self.salvar()

        if member.voice.mute and member.voice.deaf:
            return

        try:
            await member.edit(
                mute=True,
                deafen=True,
                reason=(
                    "Modo AFK: participantes não podem falar "
                    "nem escutar"
                )
            )

        except discord.Forbidden:
            await self._log(
                texto=(
                    f"⚠️ Não consegui mutar e ensurdecer "
                    f"{member.mention} na call AFK. "
                    "Verifique as permissões **Mutar membros** "
                    "e **Ensurdecer membros**."
                )
            )

        except discord.HTTPException:
            await self._log(
                texto=(
                    f"⚠️ Ocorreu um erro ao aplicar o modo "
                    f"AFK em {member.mention}."
                )
            )

    async def _remover_afk(self, member):
        """Remove o mute e o deaf do servidor ao sair do modo AFK."""
        if member.bot:
            return

        # O Discord só permite editar mute/deaf de quem está em call.
        # Se a pessoa não estiver conectada, ela continua na lista
        # de pendentes e será liberada quando entrar em outra call.
        if member.voice is None or member.voice.channel is None:
            return

        try:
            await member.edit(
                mute=False,
                deafen=False,
                reason="Saída do modo AFK: liberar áudio do participante"
            )

            self.afk_mutados.discard(member.id)
            self.salvar()

        except discord.Forbidden:
            await self._log(
                texto=(
                    f"⚠️ Não consegui desmutar/reativar o áudio de "
                    f"{member.mention} ao sair da AFK. Verifique se o bot "
                    "tem as permissões **Mutar membros** e "
                    "**Ensurdecer membros**, e se o cargo do bot está "
                    "acima do cargo do participante."
                )
            )
        except discord.HTTPException:
            await self._log(
                texto=(
                    f"⚠️ Ocorreu um erro ao remover o mute/deaf de "
                    f"{member.mention} ao sair da AFK."
                )
            )

    async def _verificar_entrada(self, member, canal):
        dados = self.calls.get(canal.id)

        if not dados or member.bot:
            return

        lock = self.locks.setdefault(
            canal.id,
            asyncio.Lock()
        )

        async with lock:
            dados = self.calls.get(canal.id)

            if (
                not dados
                or member.voice is None
                or member.voice.channel is None
            ):
                return

            if member.voice.channel.id != canal.id:
                return

            eh_afk = self.eh_call_afk(dados)

            # AFK ignora autorização: qualquer pessoa pode entrar.
            # Somente calls privadas normais exigem autorização.
            if (
                dados.get("privada", False)
                and not eh_afk
            ):
                permitidos = dados.get("permitidos", [])

                if member.id not in permitidos:
                    try:
                        await member.move_to(
                            None,
                            reason=(
                                "Entrada não autorizada "
                                "em call privada"
                            )
                        )

                        await self._log(
                            texto=(
                                f"🔒 {member.mention} tentou entrar "
                                f"na call privada {canal.mention} "
                                "sem autorização."
                            )
                        )

                    except discord.HTTPException:
                        await self._log(
                            texto=(
                                f"⚠️ Não consegui desconectar "
                                f"{member.mention}."
                            )
                        )

                    return

            # Somente uma call AFK validada pode aplicar mute/deafen.
            if eh_afk:
                await self._forcar_afk(member)

            # Calls normais continuam respeitando o limite.
            await self.aplicar_limite(canal, dados)

    # =================================================
    # APAGAR CALL
    # =================================================

    async def _apagar(self, canal):
        for membro in list(canal.members):
            self._finalizar_sessao(membro.id)

        self.calls.pop(canal.id, None)
        self.locks.pop(canal.id, None)

        self.salvar()

        try:
            await canal.delete(
                reason="Call temporária vazia"
            )
        except (
            discord.Forbidden,
            discord.HTTPException,
            discord.NotFound
        ):
            pass

    # =================================================
    # EXCLUSÃO MANUAL
    # =================================================

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, canal):
        if canal.id in self.calls:
            for membro in list(
                getattr(canal, "members", [])
            ):
                self._finalizar_sessao(membro.id)

            self.calls.pop(canal.id, None)
            self.locks.pop(canal.id, None)

            self.salvar()

    # =================================================
    # LIMPEZA AUTOMÁTICA
    # =================================================

    @tasks.loop(seconds=5)
    async def limpeza(self):
        agora = time.time()

        for cid, dados in list(self.calls.items()):
            canal = self.bot.get_channel(cid)

            if canal is None:
                self.calls.pop(cid, None)
                self.locks.pop(cid, None)
                self.salvar()
                continue

            if canal.members:
                dados["vazia_desde"] = None
                continue

            if dados.get("vazia_desde") is None:
                dados["vazia_desde"] = agora
                continue

            if (
                agora - dados["vazia_desde"]
                >= TEMPO_VAZIA_SEG
            ):
                await self._apagar(canal)

    @limpeza.before_loop
    async def antes_limpeza(self):
        await self.bot.wait_until_ready()

        for cid, dados in self.calls.items():
            canal = self.bot.get_channel(cid)

            self.locks.setdefault(
                cid,
                asyncio.Lock()
            )

            if canal:
                dados["ordem"] = [
                    membro.id
                    for membro in canal.members
                ]

                dados["vazia_desde"] = (
                    None if canal.members else time.time()
                )

        await self._reconciliar_sessoes()

        # Ao iniciar o bot, libera quem ficou preso com mute da AFK
        # e já está conectado em um canal que não é AFK.
        for guild in self.bot.guilds:
            for canal in guild.voice_channels:
                if self._canal_eh_afk(canal):
                    continue

                for membro in list(canal.members):
                    if membro.id in self.afk_mutados:
                        await self._remover_afk(membro)


# =====================================================
# SETUP
# =====================================================

async def setup(bot):
    await bot.add_cog(CallCog(bot))
