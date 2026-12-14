
"""Painel de HUDs com seleção privada, imagens no Embed e cadastro pelo dono."""

import json
import os
import re
import html
import discord
import aiohttp

from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from discord.ext import commands
from config import bot


PASTA = os.path.dirname(__file__)
ARQUIVO = os.path.join(PASTA, "catalogo_huds.json")
COR = 0x5865F2

# Cache para não precisar consultar novamente as imagens.
CACHE_IMAGENS = {}


HUDS_INICIAIS = [
    {
        "id": "famosos",
        "nome": "Menu de Famosos",
        "codigo": "#ASSET9543EB67703B4B89A3B8C25FAB1715B14407",
        "imagem": "https://ibb.co/nqL5LbNN",
        "arquivo": None,
        "descricao": (
            "⚠️ **Problemas com o código?**\n"
            "Se o HUD der **código inválido** ou estiver **banido**, baixe por arquivo:\n\n"
            "> <ARQUIVO EM BREVE>\n\n"
            "❓ **Não sabe colocar o HUD por arquivo?**\n"
            "Vá no canal <#1569546489460433037> e veja o tutorial!"
        )
    },
    {
        "id": "animes",
        "nome": "Menu de Animes",
        "codigo": "#ASSETAED2AD2751B34F45A7C53AEE40291BC66673",
        "imagem": "https://ibb.co/k6r8N3nz",
        "arquivo": "https://www.mediafire.com/file/q82iglqa6ur94ks/animes.zip/file",
        "descricao": (
            "⚠️ **Problemas com o código?**\n"
            "Se o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n"
            "❓ **Não sabe colocar o HUD por arquivo?**\n"
            "Vá no canal <#1569546489460433037> e veja o tutorial!"
        )
    },
    {
        "id": "banimento-sem-id",
        "nome": "Menu de Banimento sem ID",
        "codigo": "CODIGO INDISPONÍVEL",
        "imagem": "https://ibb.co/3mXJP6YS",
        "arquivo": "https://www.mediafire.com/file/p9juqzca8lmeoej/BANSEMID.zip/file",
        "descricao": (
            "⚠️ **Problemas com o código?**\n"
            "Se o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n"
            "❓ **Não sabe colocar o HUD por arquivo?**\n"
            "Vá no canal <#1569546489460433037> e veja o tutorial!"
        )
    },
    {
        "id": "skins-v2",
        "nome": "Menu de Skins V2",
        "codigo": "#ASSETAECFC747BB21404D8756BF1F87E6319F6673",
        "imagem": "https://ibb.co/GvRsTsKL",
        "arquivo": "https://www.mediafire.com/file/825vo00jpent6w1/SKINSV2.zip/file",
        "descricao": (
            "⚠️ **Problemas com o código?**\n"
            "Se o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n"
            "❓ **Não sabe colocar o HUD por arquivo?**\n"
            "Vá no canal <#1569546489460433037> e veja o tutorial!"
        )
    },
    {
        "id": "skins-v1",
        "nome": "Menu de Skins V1",
        "codigo": "#ASSET35E4A302A2FF4074B235AF807348A73D6673",
        "imagem": "https://ibb.co/G3kWWjKW",
        "arquivo": "https://www.mediafire.com/file/rt44vub62pb27oh/SKINV1.zip/file",
        "descricao": (
            "⚠️ **Problemas com o código?**\n"
            "Se o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n"
            "❓ **Não sabe colocar o HUD por arquivo?**\n"
            "Vá no canal <#1569546489460433037> e veja o tutorial!"
        )
    },
    {
        "id": "blocos-roxos",
        "nome": "Blocos Roxos",
        "codigo": "#ASSETA3060DC8327541D7B589CD96E61490E96673",
        "imagem": None,
        "arquivo": None,
        "descricao": (
            "📦 **O que vem no bloco:**\n"
            "> ✅ Cabelo • ✅ Rosto\n"
            "> ✅ Máscara • ✅ Camisa\n"
            "> ✅ Calça • ✅ Tênis\n"
            "> ✅ Conjuntos • ✅ Mochila\n"
            "> ✅ Punhos • ✅ Armas"
        )
    }
]


# =========================================================
# CARREGAMENTO E SALVAMENTO
# =========================================================

def carregar():
    if not os.path.exists(ARQUIVO):
        salvar(list(HUDS_INICIAIS))
        return list(HUDS_INICIAIS)

    try:
        with open(ARQUIVO, "r", encoding="utf-8") as f:
            dados = json.load(f)

        if isinstance(dados, list):
            return dados

        return list(HUDS_INICIAIS)

    except Exception as erro:
        print(f"[HUDs] Erro ao carregar catálogo: {erro}")
        return list(HUDS_INICIAIS)


def salvar(dados):
    temp = ARQUIVO + ".tmp"

    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)

    os.replace(temp, ARQUIVO)


def eh_dono(ctx):
    return bool(ctx.guild and ctx.author.id == ctx.guild.owner_id)


# =========================================================
# EXTRAÇÃO AUTOMÁTICA DA IMAGEM DO IBB
# =========================================================

class ExtratorImagem(HTMLParser):

    def __init__(self):
        super().__init__()
        self.imagem = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "meta":
            return

        atributos = dict(attrs)

        propriedade = (
            atributos.get("property")
            or atributos.get("name")
            or ""
        ).lower()

        if propriedade in ("og:image", "twitter:image"):
            self.imagem = atributos.get("content")


async def resolver_imagem(url):
    """
    Aceita links diretos e páginas do imgbb.
    Tenta encontrar a imagem original através do og:image.
    """

    if not url:
        return None

    url = url.strip()

    if url in CACHE_IMAGENS:
        return CACHE_IMAGENS[url]

    try:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            return None

        timeout = aiohttp.ClientTimeout(total=12)

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; CommunityHubBot/1.0)"
            )
        }

        async with aiohttp.ClientSession(
            timeout=timeout,
            headers=headers
        ) as session:

            async with session.get(
                url,
                allow_redirects=True
            ) as resposta:

                if resposta.status != 200:
                    print(
                        f"[HUDs] Não foi possível acessar imagem: "
                        f"HTTP {resposta.status}"
                    )
                    return None

                content_type = resposta.headers.get(
                    "Content-Type", ""
                ).lower()

                # Caso o link já seja uma imagem direta.
                if content_type.startswith("image/"):
                    imagem = str(resposta.url)
                    CACHE_IMAGENS[url] = imagem
                    return imagem

                # Caso seja uma página de compartilhamento.
                texto = await resposta.text(errors="ignore")

                parser = ExtratorImagem()
                parser.feed(texto)

                if not parser.imagem:
                    return None

                imagem = html.unescape(parser.imagem)
                imagem = urljoin(str(resposta.url), imagem)

                parsed_imagem = urlparse(imagem)

                if parsed_imagem.scheme not in ("http", "https"):
                    return None

                CACHE_IMAGENS[url] = imagem
                return imagem

    except Exception as erro:
        print(f"[HUDs] Erro ao resolver imagem: {erro}")
        return None


# =========================================================
# EMBED DO HUD
# =========================================================

async def embed_hud(hud):

    embed = discord.Embed(
        title=f"🎮 {hud['nome']}",
        description=(
            f"`{hud['codigo']}`\n"
            "-# 👆 Clique no código acima para selecionar e copiar.\n\n"
            f"{hud.get('descricao', '')}"
        ),
        color=COR
    )

    if hud.get("arquivo"):
        embed.add_field(
            name="📦 Baixar por arquivo",
            value=f"[Clique aqui para baixar]({hud['arquivo']})",
            inline=False
        )

    # A imagem aparece diretamente no Embed.
    # Não é criado campo de prévia ou link para abrir imagem.
    if hud.get("imagem"):
        imagem = await resolver_imagem(hud["imagem"])

        if imagem:
            embed.set_image(url=imagem)
        else:
            print(
                f"[HUDs] Não foi possível exibir a imagem "
                f"do HUD: {hud['nome']}"
            )

    embed.set_footer(
        text="Central de HUDs • A resposta é privada"
    )

    return embed


# =========================================================
# BOTÃO PARA MOSTRAR O CÓDIGO
# =========================================================

class CopiarCodigoView(discord.ui.View):

    def __init__(self, codigo):
        super().__init__(timeout=180)
        self.codigo = codigo

    @discord.ui.button(
        label="Mostrar código para copiar",
        emoji="📋",
        style=discord.ButtonStyle.primary
    )
    async def copiar(self, interaction, button):

        await interaction.response.send_message(
            f"📋 **Copie o código abaixo:**\n```{self.codigo}```",
            ephemeral=True
        )


# =========================================================
# SELEÇÃO DE HUD
# =========================================================

class HUDSelect(discord.ui.Select):

    def __init__(self):

        huds = carregar()

        options = [
            discord.SelectOption(
                label=h["nome"][:100],
                value=h["id"],
                description=(
                    "Ver código e materiais"
                    if not h.get("arquivo")
                    else "Ver código e baixar arquivo"
                )[:100]
            )
            for h in huds[:25]
        ]

        super().__init__(
            placeholder="Escolha um HUD para visualizar...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="huds:selecionar"
        )

    async def callback(self, interaction):

        hud = next(
            (
                h for h in carregar()
                if h["id"] == self.values[0]
            ),
            None
        )

        if not hud:
            return await interaction.response.send_message(
                "Esse HUD não está mais disponível.",
                ephemeral=True
            )

        embed = await embed_hud(hud)

        await interaction.response.send_message(
            embed=embed,
            view=CopiarCodigoView(hud["codigo"]),
            ephemeral=True
        )


class HUDSelectView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(HUDSelect())


# =========================================================
# PAINEL PRINCIPAL
# =========================================================

class HUDPanelView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Ver HUDs",
        emoji="🎮",
        style=discord.ButtonStyle.primary,
        custom_id="huds:abrir_catalogo"
    )
    async def ver_huds(self, interaction, button):

        await interaction.response.send_message(
            "📚 **Escolha qual HUD deseja visualizar:**",
            view=HUDSelectView(),
            ephemeral=True
        )


# =========================================================
# CADASTRO DE NOVOS HUDs
# =========================================================

class AddHUDModal(
    discord.ui.Modal,
    title="Adicionar HUD ao catálogo"
):

    nome = discord.ui.TextInput(
        label="Nome do HUD",
        max_length=80
    )

    codigo = discord.ui.TextInput(
        label="Código (ou CODIGO INDISPONÍVEL)",
        max_length=150
    )

    imagem = discord.ui.TextInput(
        label="Link da imagem (opcional)",
        required=False,
        max_length=300
    )

    arquivo = discord.ui.TextInput(
        label="Link do arquivo (opcional)",
        required=False,
        max_length=300
    )

    descricao = discord.ui.TextInput(
        label="Texto que aparecerá para o usuário",
        style=discord.TextStyle.paragraph,
        required=False,
        max_length=1500
    )

    async def on_submit(self, interaction):

        if not interaction.guild or (
            interaction.user.id != interaction.guild.owner_id
        ):
            return await interaction.response.send_message(
                "Somente o dono pode cadastrar HUDs.",
                ephemeral=True
            )

        nome = self.nome.value.strip()

        if not nome:
            return await interaction.response.send_message(
                "Informe um nome válido.",
                ephemeral=True
            )

        dados = carregar()

        slug = re.sub(
            r"[^a-z0-9]+",
            "-",
            nome.lower()
        ).strip("-")[:40] or "hud"

        base_slug = slug
        n = 2

        while any(h["id"] == slug for h in dados):
            slug = f"{base_slug}-{n}"
            n += 1

        dados.append({
            "id": slug,
            "nome": nome,
            "codigo": self.codigo.value.strip(),
            "imagem": self.imagem.value.strip() or None,
            "arquivo": self.arquivo.value.strip() or None,
            "descricao": self.descricao.value.strip()
        })

        salvar(dados)

        await interaction.response.send_message(
            f"✅ **{nome}** foi adicionado ao catálogo!\n"
            "O painel atualizado já mostrará esse HUD.",
            ephemeral=True
        )


class AddHUDView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(
        label="Preencher dados do HUD",
        emoji="➕",
        style=discord.ButtonStyle.success
    )
    async def abrir_modal(self, interaction, button):

        if not interaction.guild or (
            interaction.user.id != interaction.guild.owner_id
        ):
            return await interaction.response.send_message(
                "Somente o dono pode cadastrar HUDs.",
                ephemeral=True
            )

        await interaction.response.send_modal(AddHUDModal())


# =========================================================
# COMANDO: PAINEL HUDs
# =========================================================

@bot.command(name="painelhuds")
@commands.guild_only()
async def painelhuds(ctx, canal: discord.TextChannel = None):

    if not eh_dono(ctx):
        return

    canal = canal or ctx.channel

    embed = discord.Embed(
        title="🎮 CENTRAL DE HUDs",
        description=(
            "Escolha abaixo o HUD que deseja visualizar.\n"
            "A lista, o código, as imagens e os links "
            "serão exibidos somente para você.\n\n"
            "📋 **Códigos organizados para copiar**\n"
            "🖼️ **Imagens exibidas diretamente no Discord**\n"
            "📦 **Arquivos para download quando disponíveis**"
        ),
        color=COR
    )

    embed.set_footer(
        text="Central de HUDs • THEUSSYT"
    )

    await canal.send(
        embed=embed,
        view=HUDPanelView()
    )

    await ctx.send(
        f"✅ Painel de HUDs publicado em {canal.mention}.",
        delete_after=8
    )


# =========================================================
# COMANDO: ADICIONAR HUD
# =========================================================

@bot.command(name="addhud")
@commands.guild_only()
async def addhud(ctx):

    if not eh_dono(ctx):
        return

    await ctx.send(
        "➕ **Cadastrar um novo HUD**\n"
        "Clique no botão e preencha nome, código, imagem, "
        "arquivo e texto.",
        view=AddHUDView(),
        delete_after=120
    )


# =========================================================
# REGISTRO DA VIEW PERSISTENTE
# =========================================================

async def setup(bot):

    bot.add_view(HUDPanelView())
