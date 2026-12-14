# Atualização do bot — Central de Comunidade

## O que foi adicionado

- `moderacao/administracao.py`: `!bloquear [#canal]`, `!desbloquear [#canal]`, `!mute @membro 30s motivo`, `!desmute @membro`.
- `moderacao/anti_mencoes.py`: detecta repetição de menções, remove as duas mensagens mais recentes após o limite e aplica timeout de 1 hora se a pessoa insistir dentro de 1 minuto.
- `huds/catalogo.py`: `!painelhuds #canal` publica o catálogo; `!addhud` abre o cadastro por formulário. Os seis HUDs informados já estão cadastrados.
- `geral/comandos.py`: `!comandos`, disponível somente ao dono do servidor.
- `geral/traducao.py`: responda à mensagem com `!traduzir ingles`; a tradução chega por DM ao dono. Para enviar uma frase traduzida no canal: `!enviartraduzido ingles @membro texto`.
- `tickets/categorias.py`: ao abrir ticket, a pessoa escolhe entre ativação de skins, Mapa Conexão, compra de HUDs/scripts ou outros assuntos.
- `!callinfo` foi liberado para todos os membros.
- Presença do bot alterada para `✨ Community Hub • Online`.
- Anti-Nuke ajustado para não banir por uma única exclusão de figurinha; ações repetidas são necessárias em casos de stickers, webhooks e algumas alterações administrativas.

## Instalação

Na pasta do bot, execute:

```bash
pip install -r requirements.txt
```

Depois mantenha sua variável de ambiente `TOKEN` configurada como antes e inicie com:

```bash
python main.py
```

A tradução usa `deep-translator` e precisa de conexão com a internet no ambiente onde o bot roda.

## Exemplos

```text
!bloquear
!desbloquear #geral
!mute @usuario 30s Flood
!mute @usuario 15m Spam
!mute @usuario 2h Desrespeito
!desmute @usuario
!painelhuds #huds
!addhud
!comandos
!callinfo
!traduzir ingles   (respondendo à mensagem original)
!enviartraduzido ingles @usuario Hello, how are you?
```

## Observações importantes

- Os comandos administrativos continuam restritos ao dono do servidor pelo controlador central já existente.
- O `!callinfo` e `!recursos` são os comandos públicos liberados.
- O Discord não oferece aos bots um botão que escreva diretamente na área de transferência do usuário. No catálogo, o botão mostra o código em uma resposta privada, fácil de selecionar e copiar.
- Os links `ibb.co` recebidos são links de página de imagem; o bot os apresenta como prévias/links. Se algum deles não gerar miniatura no Discord, cadastre o link direto da imagem pelo `!addhud`.
- O catálogo é salvo em `huds/catalogo_huds.json` e não precisa ser editado no código para adicionar HUDs depois.
- O comportamento original de backup, calls, skins e demais extensões foi mantido, exceto as integrações descritas acima.
