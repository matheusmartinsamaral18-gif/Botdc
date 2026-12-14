"""Painel de HUDs com seleção privada e cadastro pelo dono."""
import json
import os
import re
import discord
from discord.ext import commands
from config import bot

PASTA = os.path.dirname(__file__)
ARQUIVO = os.path.join(PASTA, "catalogo_huds.json")
COR = 0x5865F2

HUDS_INICIAIS = [
    {
        "id": "famosos", "nome": "Menu de Famosos",
        "codigo": "#ASSET9543EB67703B4B89A3B8C25FAB1715B14407",
        "imagem": "https://ibb.co/nqL5LbNN", "arquivo": None,
        "descricao": "⚠️ **Problemas com o código?**\nSe o HUD der **código inválido** ou estiver **banido**, baixe por arquivo:\n\n> <ARQUIVO EM BREVE>\n\n❓ **Não sabe colocar o HUD por arquivo?**\nVá no canal <#1569546489460433037> e veja o tutorial!"
    },
    {
        "id": "animes", "nome": "Menu de Animes",
        "codigo": "#ASSETAED2AD2751B34F45A7C53AEE40291BC66673",
        "imagem": "https://ibb.co/k6r8N3nz",
        "arquivo": "https://www.mediafire.com/file/q82iglqa6ur94ks/animes.zip/file",
        "descricao": "⚠️ **Problemas com o código?**\nSe o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n❓ **Não sabe colocar o HUD por arquivo?**\nVá no canal <#1569546489460433037> e veja o tutorial!"
    },
    {
        "id": "banimento-sem-id", "nome": "Menu de Banimento sem ID",
        "codigo": "CODIGO INDISPONÍVEL",
        "imagem": "https://ibb.co/3mXJP6YS",
        "arquivo": "https://www.mediafire.com/file/p9juqzca8lmeoej/BANSEMID.zip/file",
        "descricao": "⚠️ **Problemas com o código?**\nSe o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n❓ **Não sabe colocar o HUD por arquivo?**\nVá no canal <#1569546489460433037> e veja o tutorial!"
    },
    {
        "id": "skins-v2", "nome": "Menu de Skins V2",
        "codigo": "#ASSETEECFC747BB21404D8756BF1F87E6319F6673",
        "imagem": "https://ibb.co/GvRsTsKL",
        "arquivo": "https://www.mediafire.com/file/825vo00jpent6w1/SKINSV2.zip/file",
        "descricao": "⚠️ **Problemas com o código?**\nSe o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n❓ **Não sabe colocar o HUD por arquivo?**\nVá no canal <#1569546489460433037> e veja o tutorial!"
    },
    {
        "id": "skins-v1", "nome": "Menu de Skins V1",
        "codigo": "#ASSET35E4A302A2FF4074B235AF807348A73D6673",
        "imagem": "https://ibb.co/G3kWWjKW",
        "arquivo": "https://www.mediafire.com/file/rt44vub62pb27oh/SKINV1.zip/file",
        "descricao": "⚠️ **Problemas com o código?**\nSe o HUD der **código inválido** ou estiver **banido**, baixe por arquivo.\n\n❓ **Não sabe colocar o HUD por arquivo?**\nVá no canal <#1569546489460433037> e veja o tutorial!"
    },
    {
        "id": "blocos-roxos", "nome": "Blocos Roxos",
        "codigo": "#ASSETA3060DC8327541D7B589CD96E61490E96673",
        "imagem": None, "arquivo": None,
        "descricao": "📦 **O que vem no bloco:**\n> ✅ Cabelo • ✅ Rosto\n> ✅ Máscara • ✅ Camisa\n> ✅ Calça • ✅ Tênis\n> ✅ Conjuntos • ✅ Mochila\n> ✅ Punhos • ✅ Armas"
    }
]


def carregar():
    if not os.path.exists(ARQUIVO):
        salvar(HUDS_INICIAIS)
        return list(HUDS_INICIAIS)
    try:
        with open(ARQUIVO, "r", encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, list) else list(HUDS_INICIAIS)
    except Exception:
        return list(HUDS_INICIAIS)


def salvar(dados):
    temp = ARQUIVO + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(temp, ARQUIVO)


def eh_dono(ctx):
    return bool(ctx.guild and ctx.author.id == ctx.guild.owner_id)


def embed_hud(hud):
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
        embed.add_field(name="📦 Baixar por arquivo", value=f"[Clique aqui para baixar]({hud['arquivo']})", inline=False)
    if hud.get("imagem"):
        embed.add_field(name="🖼️ Prévia do HUD", value=f"[Abrir imagem]({hud['imagem']})", inline=False)
    embed.set_footer(text="Central de HUDs • A resposta é privada")
    return embed


class CopiarCodigoView(discord.ui.View):
    def __init__(self, codigo):
        super().__init__(timeout=180)
        self.codigo = codigo

    @discord.ui.button(label="Mostrar código para copiar", emoji="📋", style=discord.ButtonStyle.primary)
    async def copiar(self, interaction, button):
        await interaction.response.send_message(
            f"Copie o código abaixo:\n```{self.codigo}```",
            ephemeral=True
        )


class HUDSelect(discord.ui.Select):
    def __init__(self):
        huds = carregar()
        options = [
            discord.SelectOption(
                label=h["nome"][:100],
                value=h["id"],
                description=("Ver código e materiais" if not h.get("arquivo") else "Ver código e baixar arquivo")
            )
            for h in huds[:25]
        ]
        super().__init__(
            placeholder="Escolha um HUD para visualizar...",
            min_values=1, max_values=1, options=options,
            custom_id="huds:selecionar"
        )

    async def callback(self, interaction):
        hud = next((h for h in carregar() if h["id"] == self.values[0]), None)
        if not hud:
            return await interaction.response.send_message("Esse HUD não está mais disponível.", ephemeral=True)
        await interaction.response.send_message(
            content=hud.get("imagem") or None,
            embed=embed_hud(hud),
            view=CopiarCodigoView(hud["codigo"]),
            ephemeral=True
        )


class HUDSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)
        self.add_item(HUDSelect())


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


class AddHUDModal(discord.ui.Modal, title="Adicionar HUD ao catálogo"):
    nome = discord.ui.TextInput(label="Nome do HUD", max_length=80)
    codigo = discord.ui.TextInput(label="Código (ou CODIGO INDISPONÍVEL)", max_length=150)
    imagem = discord.ui.TextInput(label="Link da imagem (opcional)", required=False, max_length=300)
    arquivo = discord.ui.TextInput(label="Link do arquivo (opcional)", required=False, max_length=300)
    descricao = discord.ui.TextInput(label="Texto que aparecerá para o usuário", style=discord.TextStyle.paragraph, required=False, max_length=1500)

    async def on_submit(self, interaction):
        if interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message("Somente o dono pode cadastrar HUDs.", ephemeral=True)
        nome = self.nome.value.strip()
        dados = carregar()
        slug = re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")[:40] or "hud"
        base_slug, n = slug, 2
        while any(h["id"] == slug for h in dados):
            slug = f"{base_slug}-{n}"
            n += 1
        dados.append({
            "id": slug, "nome": nome, "codigo": self.codigo.value.strip(),
            "imagem": self.imagem.value.strip() or None,
            "arquivo": self.arquivo.value.strip() or None,
            "descricao": self.descricao.value.strip()
        })
        salvar(dados)
        await interaction.response.send_message(f"✅ **{nome}** foi adicionado ao catálogo. O painel atualizado já mostrará esse HUD.", ephemeral=True)


class AddHUDView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="Preencher dados do HUD", emoji="➕", style=discord.ButtonStyle.success)
    async def abrir_modal(self, interaction, button):
        if interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message("Somente o dono pode cadastrar HUDs.", ephemeral=True)
        await interaction.response.send_modal(AddHUDModal())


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
            "A lista, o código e os links serão exibidos somente para você.\n\n"
            "📋 **Códigos organizados para copiar**\n"
            "📦 **Arquivos para download quando disponíveis**"
        ),
        color=COR
    )
    embed.set_footer(text="Central de HUDs • THEUSSYT")
    await canal.send(embed=embed, view=HUDPanelView())
    await ctx.send(f"✅ Painel de HUDs publicado em {canal.mention}.", delete_after=8)


@bot.command(name="addhud")
@commands.guild_only()
async def addhud(ctx):
    if not eh_dono(ctx):
        return
    await ctx.send(
        "➕ **Cadastrar um novo HUD**\nClique no botão e preencha nome, código, imagem, arquivo e texto.",
        view=AddHUDView(),
        delete_after=120
    )


async def setup(bot):
    bot.add_view(HUDPanelView())
