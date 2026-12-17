# -*- coding: UTF-8 -*-
"""What's new, shown once per update (the AccessWeather pattern).

Pure module: no NVDA or wx imports, so the show/don't-show decision can be
tested outside NVDA.  The newest version stays on top and must match
``manifest.ini``; if it does not, the window falls back to the newest entry
here.  Bullets are user-facing and friendly, summarising the technical
changelog in the manifests, and go through ``_()`` like every other string,
so the window follows the NVDA language in all six locales.

Decision summary (see ``shouldShowNews``):

- first run with this feature (no version saved yet, which covers both a
  fresh install and updating from a version without the window): show the
  full recent history once, as a welcome;
- same version as last seen: never show again;
- newer version than last seen: show only the versions in between;
- older version than last seen (downgrade): do not show;
- turned off in settings: do not show, and the current version is still
  recorded as seen, so turning it back on later does not resurrect stale
  news.  "Read the what's new" always shows the full history on demand.
"""

from __future__ import annotations

from .i18n import _

__all__ = [
	"CURRENT_VERSION",
	"CHANGELOG",
	"versionKey",
	"currentNews",
	"newsSince",
	"newsFor",
	"shouldShowNews",
	"formatNews",
	"newsItems",
]

#: Must match ``version`` in manifest.ini (checked by the tests).
CURRENT_VERSION = "1.6.3"

CHANGELOG = (
	(
		"1.6.3",
		(
			_(
				"Na janela de histórico, o campo de busca agora anuncia o rótulo Buscar no histórico ao receber foco com Tab, como os outros campos."
			),
		),
	),
	(
		"1.6.2",
		(
			_(
				"A ajuda virou uma lista: cada assunto é um item com o texto completo, para ler com as setas para cima e para baixo, tanto pelo atalho e pelo menu quanto pelo botão Ajuda e pelo F1 da paleta. A janela de novidades, inclusive a que abre sozinha ao atualizar, também virou lista do mesmo jeito. Na janela de histórico, os campos de busca, a lista de itens e a prévia agora têm rótulos anunciados pelo NVDA."
			),
		),
	),
	(
		"1.6.1",
		(
			_(
				"Corrigidos os atalhos de ajuda e de histórico: a ajuda não congela mais o NVDA ao abrir, e o histórico volta a responder. Se o histórico estiver desligado numa configuração antiga, o comando agora avisa falado e a caixa Salvar histórico neste computador voltou às configurações, grupo Sistema, para ligar ou desligar quando quiser."
			),
		),
	),
	(
		"1.6.0",
		(
			_(
				"Ditar em silêncio agora avisa \"Nenhum áudio detectado.\" e não insere nada, no ditado, no ditar e traduzir e ao ditar a pergunta sobre a imagem. Fala baixinho de verdade continua transcrevendo."
			),
			_(
				"Descrever a tela, uma janela ou o foco funciona com a cortina de tela do NVDA ligada: ela é desligada só para a captura e religada imediatamente depois, exatamente como estava, temporária ou permanente, sem configuração para mexer. Se não der para desligar a cortina com segurança, o AccessCription avisa em vez de descrever uma tela preta."
			),
		),
	),
	(
		"1.5.0",
		(
			_(
				"Quando o provedor online está sobrecarregado ou a conexão cai, a chamada online agora é repetida antes de voltar para o modelo local: em Configurações, grupo Modelos online, o campo Tentativas online em erro temporário escolhe quantas vezes repetir (de 0 a 5, padrão 2), esperando 5 segundos entre cada uma. Vale para descrição e perguntas (Gemini), ditado, limpeza e reescrita (Groq) e tradução online. Chave recusada, limite de uso e modelo indisponível não são repetidos, e parar os modelos cancela também durante a espera."
			),
		),
	),
	(
		"1.4.1",
		(
			_(
				"Na janela de Perguntar sobre a última imagem, a descrição inicial agora é o primeiro item da lista do histórico, com o texto completo para reler com as setas antes das perguntas e respostas, e o botão Copiar conversa copia a descrição junto."
			),
		),
	),
	(
		"1.4.0",
		(
			_(
				"O histórico da janela de Perguntar sobre a última imagem virou uma lista: cada pergunta e cada resposta é um item com o texto completo, para ler com as setas para cima e para baixo sem precisar dar Enter. O botão Copiar conversa copia perguntas e respostas inteiras."
			),
			_(
				"O vocabulário do ditado já vem com uma listinha inicial de nomes próprios (ditado, AccessCription, NVDA, Laís, Freight Fate e outros) para o reconhecimento não trocar essas palavras. Para editar, abra as configurações, grupo Ditado, campo Vocabulário do ditado, e separe os termos por vírgula; o que você já tinha digitado continua como estava."
			),
		),
	),
	(
		"1.3.1",
		(
			_(
				"Ao perguntar sobre a última imagem, nenhuma janela "
				"extra abre mais ao dar Enter: o NVDA apenas diz "
				"\"Perguntando…\" e a resposta entra no histórico da "
				"própria janela, sem janela de resultado por cima."
			),
		),
	),
	(
		"1.3.0",
		(
			_(
				"A janela de Perguntar sobre a última imagem agora "
				"continua aberta: Enter envia a pergunta, a resposta "
				"entra no histórico de perguntas e respostas dentro "
				"da própria janela para reler, o campo fica limpo "
				"para a próxima pergunta e só Esc ou o botão Fechar "
				"fecha. Se der erro, ele aparece no histórico e é "
				"falado sem fechar a janela."
			),
		),
	),
	(
		"1.2.1",
		(
			_(
				"Corrigida a descrição online pela Gemini: o Google "
				"aposentou o modelo usado antes para usuários novos, "
				"então o AccessCription agora usa o modelo atual "
				"indicado pelo Google e, se ele também não estiver "
				"disponível na conta, tenta outro modelo da Gemini "
				"automaticamente e avisa, antes de voltar para o "
				"modelo local."
			),
		),
	),
	(
		"1.2.0",
		(
			_(
				"Descrição e perguntas sobre a imagem agora podem rodar "
				"online pela Gemini: ligando os modelos online e "
				"escolhendo Online (Gemini) para descrição e perguntas, "
				"com a sua chave guardada, a descrição da tela ou da "
				"imagem e as perguntas sobre a última imagem são feitas "
				"pela Gemini, com o mesmo prompt editável e o mesmo "
				"idioma de antes. Sem internet, com erro ou com a cota "
				"atingida, volta sozinho para o modelo local e avisa."
			),
			_(
				"Os modelos da Gemini e do Groq para limpeza e "
				"reescrita não são mais escolhidos nas configurações: "
				"o AccessCription usa um modelo fixo que funciona, e "
				"se ele não estiver disponível na conta, tenta outro "
				"automaticamente e avisa, sem mandar escolher modelo."
			),
		),
	),
	(
		"1.1.0",
		(
			_(
				"Corrigido o congelamento ao abrir a janela de modos de "
				"reescrita: ela abre sem travar o NVDA, Esc cancela "
				"limpo e, se algo der errado, o erro é falado."
			),
		),
	),
	(
		"1.0.9",
		(
			_(
				"O estilo saiu do ditado e foi para a reescrita: a "
				"limpeza do ditado agora só corrige, com modelo forte "
				"do Groq e sem preâmbulo conversador na resposta. "
				"Reescrever abre antes uma janela de modos: corrigir, "
				"formal, casual, resumida, detalhada, técnica, "
				"descontraída ou instrução livre, online pelo Groq ou "
				"local."
			),
		),
	),
	(
		"1.0.8",
		(
			_(
				"Rodada de correções do ditado: a limpeza online pelo "
				"Groq usa um modelo disponível na conta gratuita e a "
				"lista nas configurações mostra os modelos que a sua "
				"chave alcança; e-mails, sites e telefones ditados saem "
				"mais certinhos, sem www colado onde não deve; o modelo "
				"automático escolhe o melhor modelo instalado e nunca "
				"bloqueia o ditado online; os avisos de erro são falados "
				"depois que o texto é inserido, sem corte; e ditados "
				"longos são transcritos em pedaços, sem truncar no meio."
			),
		),
	),
	(
		"1.0.7",
		(
			_(
				"Limpeza e estilo do ditado pelo Groq: ligando os modelos "
				"online e escolhendo Online (Groq) para a limpeza do "
				"ditado, o texto ditado é corrigido por um modelo de "
				"texto do Groq, com a mesma chave do ditado, arrumando "
				"pontuação e palavras claramente transcritas erradas. "
				"Nas configurações do ditado dá para escolher o estilo "
				"da escrita: como falado, casual, formal, técnico ou "
				"descontraído. Se o Groq falhar, a limpeza volta para "
				"o modelo local e avisa, sem perder o ditado."
			),
		),
	),
	(
		"1.0.6",
		(
			_(
				"E-mails e sites ditados agora saem juntinhos e em minúsculas: "
				"fale \"tadeu ponto junior arroba gmail ponto com\" ou dite o "
				"endereço corrido, que o AccessCription reconhece o padrão, "
				"junta os pedaços e coloca o arroba antes do provedor "
				"conhecido. Vale também para sites com www e telefones "
				"celulares ditados em grupos; frases normais com a palavra "
				"ponto não mudam."
			),
		),
	),
	(
		"1.0.5",
		(
			_(
				"Pontuação do ditado reforçada: o exemplo que orienta o "
				"Whisper ficou mais longo e variado, com vírgulas, "
				"perguntas e exclamações, para ele esquecer menos a "
				"pontuação em frases longas, no Groq e no modelo local. "
				"Se mesmo assim uma frase longa voltar sem pontuação "
				"nenhuma, o AccessCription aplica o mínimo, maiúscula "
				"inicial e ponto final, sem inventar vírgulas no meio."
			),
		),
	),
	(
		"1.0.4",
		(
			_(
				"Correção da pontuação do ditado: o Whisper agora recebe "
				"uma frase de exemplo pontuada e com maiúsculas no idioma "
				"do ditado, junto com o seu vocabulário, para o ditado "
				"online pelo Groq, e o local também, voltar com pontuação "
				"e maiúsculas mesmo com a limpeza desligada."
			),
		),
	),
	(
		"1.0.3",
		(
			_(
				"Ditado online pelo Groq: ligando os modelos online e "
				"escolhendo Online (Groq) para o ditado nas configurações, "
				"a gravação é transcrita pelo Whisper do Groq, rápido e "
				"preciso, respeitando o idioma do ditado e o vocabulário. "
				"Vale também para ditar e traduzir e para ditar a pergunta "
				"sobre a imagem. A limpeza do ditado continua local por "
				"enquanto."
			),
			_(
				"Se o Groq falhar, chave recusada, limite de uso, sem "
				"internet ou gravação longa demais, o AccessCription avisa "
				"o motivo e transcreve com o modelo local, sem perder a "
				"gravação."
			),
		),
	),
	(
		"1.0.2",
		(
			_(
				"Correção ao aplicar as configurações: salvar não pode "
				"mais travar nem derrubar o NVDA. Cada etapa é protegida "
				"e registrada no log, as chaves e o prompt são gravados "
				"em segundo plano, e se algo falhar aparece um aviso "
				"claro. Chaves antigas que não abrem neste computador "
				"são preservadas em vez de apagadas ao salvar."
			),
		),
	),
	(
		"1.0.1",
		(
			_(
				"Correção do teste de chave da Gemini: as chaves novas do "
				"Google AI Studio, que começam com AQ., agora são aceitas, "
				"junto com as antigas que começam com AIza. Se o provedor "
				"responder que a cota ou o limite de uso foi atingido, a "
				"mensagem agora diz isso com clareza."
			),
		),
	),
	(
		"1.0.0",
		(
			_(
				"Versão 1.0.0: o AccessCription chega à primeira versão "
				"estável, com modelos online opcionais. Desligados por "
				"padrão, tudo continua rodando neste computador; ligando "
				"em Configurações, grupo Modelos online, cada função pode "
				"rodar local ou online."
			),
			_(
				"A tradução online já funciona pelo Microsoft Translator, "
				"sem chave e bem rápida, nos comandos de traduzir seleção, "
				"área de transferência, último texto falado e ditar e "
				"traduzir. Sem internet ou com erro, volta sozinha para o "
				"modelo local e avisa."
			),
			_(
				"As configurações já trazem as escolhas por função, os "
				"modelos da Gemini e do Groq, os campos de chave "
				"criptografados neste computador e o botão de testar a "
				"chave. Descrição, perguntas e reescrita pela Gemini e "
				"ditado pelo Groq chegam nas próximas etapas."
			),
		),
	),
	(
		"0.4.21",
		(
			_(
				"Nova janela de novidades: a cada atualização, o AccessCription "
				"mostra o que mudou, com o histórico das versões recentes. "
				"Dá para reler quando quiser pela paleta, pelo menu Ferramentas "
				"ou nas configurações, e desligar nas configurações ou na "
				"própria janela."
			),
		),
	),
	(
		"0.4.20",
		(
			_(
				"Uma tarefa por vez: se uma descrição, tradução, reescrita, "
				"pergunta ou ditado já estiver trabalhando, outro comando avisa "
				"o que está em andamento, sem enfileirar e sem travar."
			),
			_(
				"Parar os modelos continua cancelando a tarefa ativa; ajuda, "
				"configurações, paleta e histórico continuam disponíveis "
				"durante a tarefa."
			),
		),
	),
	(
		"0.4.19",
		(
			_(
				"Corrigida a travada ao parar os modelos: o aviso de que os "
				"modelos pararam e a memória foi liberada agora chega, e parar "
				"não congela mais o NVDA."
			),
			_("Apertar parar de novo durante a parada só avisa que já está parando."),
		),
	),
	(
		"0.4.18",
		(
			_(
				"Novo comando Perguntar sobre a última imagem: depois de "
				"descrever uma imagem, faça perguntas sobre ela, por exemplo a "
				"cor de uma roupa, sem descrever tudo de novo."
			),
			_(
				"A pergunta pode ser digitada ou ditada por voz, e as perguntas "
				"seguintes mantêm o contexto da conversa sobre aquela imagem."
			),
			_(
				"A imagem e a descrição ficam só na memória: parar os modelos "
				"não apaga, fechar o NVDA apaga."
			),
		),
	),
	(
		"0.4.17",
		(
			_(
				"Os avisos de conclusão não são mais cortados: depois de ditar "
				"ou reescrever, a mensagem de que o texto foi inserido chega "
				"inteira."
			),
			_(
				"Cancelar a fala em fluxo não silencia mais o NVDA inteiro "
				"quando nada foi falado."
			),
		),
	),
	(
		"0.4.16",
		(
			_(
				"Novo comando Traduzir o último texto falado: traduz a última "
				"coisa que o NVDA falou, entre os idiomas de tradução das "
				"configurações."
			),
			_(
				"Só o último texto fica guardado, na memória, e a fala do "
				"próprio AccessCription não entra nessa captura."
			),
		),
	),
	(
		"0.4.15",
		(
			_(
				"Seis idiomas: a interface, a ajuda, as configurações e os "
				"prompts do modelo agora estão em português (Brasil e "
				"Portugal), inglês, espanhol, francês, alemão e italiano, "
				"seguindo o idioma do NVDA."
			),
			_(
				"Comandos de pontuação falados, estilos de reescrita e "
				"rótulos de contexto também foram traduzidos."
			),
			_("Configurações antigas continuam funcionando."),
		),
	),
	(
		"0.4.14",
		(
			_(
				"O comando Cancelar a tarefa atual foi removido: ele fazia o "
				"mesmo que Parar os modelos e liberar memória, que ficou como "
				"comando único."
			),
			_(
				"Parar os modelos cancela qualquer tarefa ou gravação em "
				"andamento e libera a memória; no próximo uso, os modelos "
				"acordam sozinhos."
			),
		),
	),
	(
		"0.4.13",
		(
			_(
				"Cancelar agora cancela de verdade: o modelo que está "
				"trabalhando é parado e o processador é liberado em segundos, "
				"em vez de ficar ocupado até a resposta terminar."
			),
			_("Modelo aquecido e sem tarefa não é fechado ao cancelar."),
		),
	),
	(
		"0.4.12",
		(
			_(
				"Bipe de progresso: enquanto uma tarefa trabalha, um bipe "
				"curto a cada 2 segundos mostra que ela não travou. Tarefas "
				"rápidas não bipam e a gravação do ditado nunca bipa."
			),
			_(
				"Dá para desligar o bipe em Configurações, grupo Resultados, "
				"Bipar enquanto trabalha."
			),
			_(
				"Novo comando Cancelar a tarefa atual, na paleta e como gesto "
				"atribuível no gestor de gestos."
			),
		),
	),
	(
		"0.4.11",
		(
			_(
				"Novo comando Parar os modelos e liberar memória, na paleta e "
				"como gesto atribuível: cancela a tarefa em andamento, fecha "
				"os modelos locais e libera a memória."
			),
			_("No próximo uso, os modelos acordam sozinhos."),
		),
	),
	(
		"0.4.10",
		(
			_(
				"Corrigido o Traduzir a seleção dizer que nada estava "
				"selecionado: agora a seleção é procurada no foco, no modo de "
				"navegação, no objeto do navegador e na posição de revisão."
			),
			_(
				"Reescrever e descrever usam a mesma procura de seleção, e o "
				"aviso falado redundante no fim da tradução foi removido."
			),
		),
	),
	(
		"0.4.9",
		(
			_(
				"Corrigidos os resultados silenciosos: com Falar os resultados "
				"ligado, a descrição e as outras tarefas falam o resultado "
				"completo ao terminar, mesmo com a fala em fluxo desligada "
				"numa configuração antiga."
			),
		),
	),
	(
		"0.4.8",
		(
			_(
				"Descrever a área de transferência agora reconhece também o "
				"arquivo de imagem copiado no Explorador, com Ctrl+C sobre a "
				"foto, e não só a imagem copiada."
			),
			_(
				"Arquivo que não é imagem e texto copiado são avisados com "
				"clareza, e a janela de resultado respeita a configuração "
				"Mostrar janela com o resultado."
			),
		),
	),
	(
		"0.4.7",
		(
			_(
				"A tradução obedece melhor ao idioma de destino, em vez de "
				"responder no idioma do texto original."
			),
			_(
				"Novo grupo Resultados nas configurações: falar os resultados, "
				"mostrar janela com o resultado e copiar o resultado para a "
				"área de transferência."
			),
			_(
				"Reescrever substitui direto o texto selecionado, sem janela "
				"de prévia; se não der para substituir, o resultado vai para "
				"a área de transferência."
			),
		),
	),
	(
		"0.4.6",
		(
			_(
				"Corrigido o ditar e traduzir, que falhava ao usar o modelo "
				"automático."
			),
			_(
				"Todos os comandos da paleta viraram gestos atribuíveis no "
				"gestor de gestos, incluindo descrever automaticamente, "
				"descrever o objeto do navegador, gerenciar modelos e ajuda."
			),
		),
	),
	(
		"0.4.5",
		(
			_(
				"Tradução local, sem internet: ditar e traduzir, com idioma "
				"de destino nas configurações, e traduzir a seleção ou a área "
				"de transferência, com origem automática."
			),
			_(
				"Escolha de processamento dos modelos: Automático, Somente "
				"processador ou Placa de vídeo, com volta automática para o "
				"processador se a placa não funcionar."
			),
			_(
				"As listas de modelos mostram só os instalados, e o botão de "
				"testar os modelos ganhou nome claro: Testar modelos agora."
			),
		),
	),
	(
		"0.4.4",
		(
			_(
				"Configurações numa categoria única, com os controles "
				"avançados organizados em grupos."
			),
			_(
				"Fotos e imagens da área de transferência são reduzidas para "
				"descrever mais rápido; capturas de tela e janela mantêm o "
				"tamanho maior para não prejudicar texto pequeno."
			),
			_(
				"Prompt de descrição padrão mais enxuto: o nível de detalhe "
				"se controla pelo próprio prompt editável."
			),
		),
	),
	(
		"0.4.3",
		(
			_(
				"Configurações drasticamente mais simples: só o essencial na "
				"tela principal, com modelos de ditado e de descrição, prompt "
				"de descrição editável e idioma do ditado."
			),
			_(
				"Ajustes técnicos, como núcleos do processador no automático "
				"e desligamento dos modelos após 10 minutos ociosos, viraram "
				"padrões embutidos no código."
			),
		),
	),
)


def versionKey(version) -> tuple:
	"""Turns "0.4.21" into (0, 4, 21), ignoring trailing zeros."""
	parts = []
	for piece in str(version or "").split("."):
		digits = "".join(char for char in piece if char.isdigit())
		parts.append(int(digits) if digits else 0)
	while parts and parts[-1] == 0:
		parts.pop()
	return tuple(parts) or (0,)


def _entryFor(version, allowFallback=True) -> list:
	key = versionKey(version)
	for entryVersion, bullets in CHANGELOG:
		if versionKey(entryVersion) == key:
			return [(entryVersion, bullets)]
	if allowFallback and CHANGELOG:
		return [CHANGELOG[0]]
	return []


def currentNews(version=CURRENT_VERSION) -> list:
	"""Entry for the current version (or the newest, if unlisted)."""
	return _entryFor(version)


def newsSince(seenVersion) -> list:
	"""Every entry newer than the one already seen, newest first."""
	seen = versionKey(seenVersion)
	return [
		(entryVersion, bullets)
		for entryVersion, bullets in CHANGELOG
		if versionKey(entryVersion) > seen
	]


def newsFor(seenVersion, version=CURRENT_VERSION) -> list:
	"""Entries to show on load: full history first time, then only new ones."""
	if not str(seenVersion or "").strip():
		# First run with this feature: fresh install, or updating from a
		# version that had no what's-new window.  Either way the whole
		# recent history is the welcome.
		return list(CHANGELOG)
	entries = newsSince(seenVersion)
	return entries or currentNews(version)


def shouldShowNews(seenVersion, version=CURRENT_VERSION, enabled=True) -> bool:
	"""Whether the window opens by itself on load.

	Pure decision, no side effects: the caller records ``version`` as seen
	afterwards whether the window was shown or not, so the same version
	never pops up twice and re-enabling later shows no stale news.
	"""
	if not enabled:
		return False
	if not str(seenVersion or "").strip():
		return True
	return versionKey(version) > versionKey(seenVersion)


def newsItems(entries) -> list:
	"""List items for the window: version heading, then each change."""
	items = []
	for entryVersion, bullets in entries:
		items.append(_("Versão {version}").format(version=entryVersion))
		items.extend(bullets)
	return items


def formatNews(entries) -> str:
	"""Plain text for the window, newest version first."""
	blocks = []
	for entryVersion, bullets in entries:
		lines = [_("Versão {version}").format(version=entryVersion)]
		lines.extend("- " + bullet for bullet in bullets)
		blocks.append("\n".join(lines))
	return "\n\n".join(blocks)
