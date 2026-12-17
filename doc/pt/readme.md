# AccessCription

O AccessCription é um add-on do NVDA que usa IA para descrever telas e imagens,
ditar por voz, traduzir, reescrever textos e responder perguntas sobre conteúdo. Ele foi
feito primeiro para pessoas cegas e com baixa visão: toda ação mostra um
resultado acessível e pode falar a resposta enquanto ela chega.

A versão 1.0.0 é a primeira versão estável. Ela continua **local primeiro**:
o AccessCription baixa os modelos uma vez e, depois disso, Descrever, Ditar,
Traduzir, Reescrever e Perguntar funcionam sem internet, com llama.cpp e
whisper.cpp gerenciados pelo próprio add-on. Não há telemetria nem WebView.

Modelos online opcionais, desligados por padrão. Ligando
**Permitir modelos online** nas configurações (grupo Modelos online), cada
função pode rodar neste computador ou online: ditado, limpeza do ditado e reescrita pelo Groq (mesma chave), tradução
pelo Microsoft Translator (sem chave) e descrição e perguntas pela Gemini.
Tradução, ditado, limpeza, reescrita, descrição e perguntas online já
funcionam de ponta a ponta, com os campos de chave criptografados e o
botão de testar a chave nas configurações. Os modelos da Gemini e do
Groq para limpeza e reescrita são fixos, escolhidos pelo AccessCription. A limpeza do ditado só corrige;
o estilo mora na reescrita, que abre uma janela de modos (corrigir, formal,
casual, resumida, detalhada, técnica, descontraída ou instrução livre). Só o conteúdo da função escolhida sai do computador, e só quando
você usa o comando; sem internet ou com erro online, o AccessCription volta
sozinho para o modelo local e avisa. Se o provedor estiver sobrecarregado ou a conexão cair, a chamada online é repetida antes disso: o campo **Tentativas online em erro temporário** (grupo Modelos online, de 0 a 5, padrão 2) escolhe quantas vezes, esperando 5 segundos entre cada uma.

## Requisitos

- NVDA 2026.1 ou mais recente (Windows 10/11, 64 bits).
- **Runtime local:** cerca de 3,4 GB para o conjunto recomendado (visão, fala e
  os dois servidores) ou cerca de 2,4 GB para o conjunto só de texto. É preciso
  internet uma vez para baixar os componentes; depois disso, nada é enviado.
- Nenhum pacote Python extra dentro do NVDA.

## Instalação

1. Baixe `AccessCription-1.6.3.nvda-addon` na página de releases.
2. Pressione Enter sobre o arquivo, ou use NVDA, Ferramentas, Loja de add-ons,
   Instalar a partir de arquivo.
3. Reinicie o NVDA quando solicitado.

## Primeiros passos

1. Abra NVDA, Ferramentas, AccessCription, **Modelos e runtime local…** (ou, em
   Configurações do NVDA, AccessCription, **Baixar e gerenciar modelos…**).
2. Pressione **Baixar recomendados** e aguarde. Os downloads podem ser
   cancelados e retomados; cada arquivo é conferido com SHA-256.
3. Feche o diálogo. O runtime inicia sozinho na primeira ação e pode ser
   iniciado ou parado manualmente no mesmo diálogo.
4. Pressione **NVDA+Alt+Espaço** para abrir a paleta de comandos.

Ditar em silêncio avisa "Nenhum áudio detectado." e não insere nada. Descrever a tela, uma janela ou o foco funciona com a cortina de tela do NVDA ligada: ela é desligada só para a captura e religada imediatamente depois, exatamente como estava.

A interface segue o idioma do NVDA e está disponível em português (Brasil e
Portugal), inglês, espanhol, francês, alemão e italiano, com ajuda e prompts
nos seis idiomas.

O conjunto recomendado inclui o modelo de visão Qwen2.5-VL 3B, o projetor,
o Whisper Base e os servidores llama.cpp/whisper.cpp. Há também um conjunto só
de texto (Qwen2.5 3B Instruct e Whisper Base) para computadores com menos
espaço em disco.

A cada atualização, uma janela de novidades mostra o que mudou, com o
histórico amigável das versões recentes (da 0.4.3 em diante), da mais
recente para a mais antiga. Dá para reler quando quiser pela paleta, pelo
menu Ferramentas ou pelo botão **Ler as novidades** nas configurações (grupo
Sistema), onde **Mostrar novidades ao atualizar** também desliga a janela; a
própria janela tem a caixa "Não mostrar novidades nas próximas
atualizações". Ela abre sem bloquear, alguns segundos depois que o NVDA
inicia, uma vez por versão.

## Recursos

### Descrever

A paleta oferece uma ação inteligente e escopos explícitos:

- elemento em foco;
- janela atual;
- monitor inteiro;
- imagem ou texto da área de transferência;
- objeto do navegador do NVDA.

O AccessCription captura um PNG da área da tela, acrescenta contexto de
acessibilidade limitado, o foco e a seleção, e pede a descrição ao modelo. A
resposta é falada frase por frase e aparece em um painel não modal com os
botões **Copiar**, **Inserir**, **Repetir**, **Modelo**, **Parar** e
**Copiar diagnóstico**. `Esc` fecha o painel.

### Traduzir

Tradução local com o mesmo modelo da descrição, sem internet, ou online pelo
Microsoft Translator, sem chave, se você ligar os modelos online e escolher
tradução online nas configurações. Sem internet ou com erro online, volta
sozinha para o modelo local e avisa. **Ditar e
traduzir** transcreve a fala (idioma de origem automático) e entrega o texto
já traduzido e pontuado no idioma de destino das configurações, seguindo o
modo do ditado. **Traduzir a seleção** e **Traduzir a área de transferência**
usam os idiomas de origem (com Automático) e destino das configurações; o
resultado é falado e aparece no painel, com Copiar e Inserir. Os comandos
ficam na paleta, no menu Ferramentas, AccessCription, e podem receber
atalhos em Gestos de entrada.

**Traduzir o último texto falado** traduz a última coisa que o NVDA
falou, entre os mesmos idiomas de origem e destino. Só o último texto
útil fica guardado, só na memória e nunca em disco; a fala do próprio
AccessCription e a navegação na paleta não entram nessa captura.

### Ditar

O mesmo comando inicia e encerra a gravação (MCI do Windows, dispositivo de
entrada padrão). Depois da transcrição, o texto pode:

- ser revisado antes de inserir (padrão);
- ser inserido direto no campo que estava em foco;
- ser copiado para a área de transferência.

Comandos de pontuação falados ("vírgula", "ponto", "nova linha" etc.) podem ser
aplicados localmente. Uma limpeza opcional por IA pode corrigir apenas a
pontuação ou fazer uma limpeza leve sem mudar o significado; com a limpeza
desligada, o ditado não carrega o modelo de texto. O ditado usa o Whisper local.

### Reescrever

Reescrever usa a seleção atual; se não houver seleção, usa a área de
transferência. Antes de reescrever, abre uma janela de modos: corrigir, formal, casual,
resumida, detalhada, técnica, descontraída ou instrução livre. O texto
reescrito substitui a seleção direto no lugar; se não der, vai para a área
de transferência. Online, a reescrita usa o Groq; sem internet ou com erro,
volta ao modelo local e avisa.

### Perguntar

Perguntar abre um diálogo de conversa. Você pode anexar a seleção atual, o texto
da área de transferência, o contexto da tela/árvore de acessibilidade e/ou uma
imagem da tela, e então fazer perguntas de acompanhamento. As respostas podem
ser faladas enquanto chegam.

**Perguntar sobre a última imagem** faz perguntas de acompanhamento sobre a última imagem descrita (por exemplo, a cor de uma roupa) sem descrever de novo. A pergunta pode ser digitada ou ditada; a imagem e a descrição ficam só na memória, parar os modelos não apaga e fechar o NVDA apaga. A janela continua aberta depois de cada resposta, com as perguntas e respostas guardadas nela para reler; Enter pergunta a próxima, Esc ou Fechar fecha. Ao dar Enter, nenhuma janela extra abre: o NVDA apenas diz “Perguntando…” e a resposta entra no histórico da mesma janela. O histórico é uma lista: a descrição inicial é o primeiro item, e cada pergunta e cada resposta é um item com o texto completo, para ler com as setas, e o botão Copiar conversa copia tudo, descrição incluída. O vocabulário do ditado já vem com uma listinha inicial de nomes próprios; para editar, configurações, grupo Ditado, campo Vocabulário do ditado, termos separados por vírgula.

### Histórico

Quando o histórico está ativado, reescritas, ditados (opcional) e conversas de
Perguntar ficam salvos neste computador e cifrados com DPAPI do Windows (presos
à conta de usuário). O diálogo de Histórico permite copiar, inserir, renomear,
fixar, exportar ou excluir itens. Ele pode ser desativado nas configurações.

## Runtime local

- **Componentes:** llama.cpp `b13171` (CPU, x64) para texto e visão, e
  whisper.cpp `b5907` (CPU, x64) para fala, ambos fixados e verificados.
- **Modelos:** Qwen2.5-VL 3B Instruct Q4_K_M com projetor de visão f16,
  Qwen2.5 3B Instruct Q4_K_M (só texto), Whisper Tiny/Base/Small.
- **Armazenamento:** os binários são extraídos em `runtime/` e os modelos em
  `models/` na pasta de dados do add-on. Os downloads ficam em `downloads/`.
- **Ciclo de vida:** os servidores iniciam sob demanda em `127.0.0.1` com porta
  livre, usam um modelo por servidor e desligam após 10 minutos ociosos
  (padrão embutido no código).
- **Configurações:** uma única categoria AccessCription, em grupos: modelos
  de ditado e de descrição, prompt de descrição editável (é nele que se pede
  mais ou menos detalhe), idioma, modo e limpeza do ditado, vocabulário,
  falar resultados e nível do log. Ajustes técnicos
  (threads da CPU automáticas, contexto, tempo ocioso, tempos limite) são
  padrões embutidos no código.
- **Offline por padrão:** depois do download, nada usa a rede, a menos que
  você ligue os modelos online e escolha uma função online. O cliente local
  só aceita falar com `127.0.0.1`/`localhost`.

## Atalhos

Só um gesto vem definido: **NVDA+Alt+Espaço** abre a paleta. Os demais comandos
ficam em NVDA, Preferências, Gestos de entrada, categoria **AccessCription**,
para você escolher um gesto sem conflito. O add-on nunca cria atalhos extras
sozinho.

Os comandos incluem Descrever (foco/janela/tela/área de transferência/navegador),
Ditar, Reescrever, Perguntar, Histórico, Abrir configurações e Parar os
modelos e liberar memória (fecha os modelos locais e libera a memória,
cancelando qualquer tarefa ou gravação em andamento; eles acordam sozinhos
no próximo uso).

Enquanto uma tarefa trabalha, um bipe curto a cada 2 segundos mostra que ela
não travou (primeiro bipe só depois de 2 segundos, então tarefas rápidas não
bipam; a gravação do ditado nunca bipa). Dá para desligar em Configurações,
grupo Resultados, "Bipar enquanto trabalha".

## Privacidade

- Com os modelos online desligados, nada sai deste computador: texto,
  imagens e áudio são processados pelos servidores locais. Ligando, só o
  conteúdo da função escolhida como online é enviado ao provedor dela, e só
  quando você usa o comando.
- As chaves da Gemini e do Groq ficam em `secrets.dat`, criptografadas com
  DPAPI e presas à sua conta do Windows; nunca em texto puro, nunca no log.
- O download de modelos acessa GitHub e Hugging Face somente quando você
  pressiona um botão; o add-on nunca procura atualizações sozinho.
- Prompts, respostas, imagens e áudio nunca são gravados no log. Diagnósticos
  são redigidos antes de chegar à área de transferência ou ao arquivo.
- O histórico local é cifrado com DPAPI (preso à sua conta do Windows) e pode ser desativado ou apagado.
- Não há telemetria, analytics, envio de falhas nem log remoto.

## Pasta de dados

Tudo fica em `%APPDATA%\nvda\accesscription` (ou na pasta equivalente de uma
cópia portátil do NVDA):

```
accesscription/
  prompts/           seus prompts personalizados
  history/           histórico local cifrado
  logs/              log redigido, com rotação
  models/            modelos locais baixados
  runtime/           servidores llama.cpp e whisper.cpp extraídos
  downloads/         downloads parciais e verificados
  secrets.dat        chaves online criptografadas (DPAPI)
```

Se você veio de uma versão anterior, o arquivo `providers.json` não é mais
usado e pode ser apagado. O `secrets.dat` guarda as chaves online da 1.0.0
em diante, criptografadas.

A desinstalação pergunta se você quer apagar essa pasta. Responder Não mantém as
configurações e os modelos para uma futura reinstalação. Atualizar o add-on
nunca apaga os dados.

## Limitações atuais

- O processamento dos modelos é escolhido nas configurações: Automático
  (processador, o mais rápido nos testes com placa integrada), Somente
  processador, ou Placa de vídeo. Placa de vídeo usa o motor Vulkan
  (download opcional em Baixar e gerenciar modelos, pensado para placas
  dedicadas) e volta sozinho para o processador se a placa não responder.
  O whisper.cpp continua só CPU. Em máquina sem GPU
  dedicada, descrever uma imagem pode levar dezenas de segundos; fotos e
  imagens da área de transferência são reduzidas a 1024px para acelerar,
  capturas de tela/janela mantêm 1568px.
- O download dos modelos precisa de internet uma vez; não há verificação de
  atualizações em segundo plano.
- Modelos online são opcionais e desligados por padrão. Tradução
  (Microsoft Translator), ditado, limpeza e reescrita (Groq) e descrição
  e perguntas (Gemini) online funcionam, com volta automática ao modelo
  local e aviso em erro, cota ou sem internet. Gravações acima de cerca de 25 MB (uns 13 minutos) vão
  direto para o modelo local no Groq. Não há suporte a servidores externos como Ollama e
  LM Studio.
- Somente x64 é empacotado. Versões ARM64 não estão incluídas nesta release.
- Interface, ajuda e prompts existem em português, inglês, espanhol, francês, alemão e italiano.
- O caminho oficial de compilação com SCons é suportado pelo modelo, mas esta
  máquina pode não ter SCons/gettext/markdown instalados; o
  `tools/build_addon.py` cria o pacote instalável com a biblioteca padrão.

## Desenvolvimento

O add-on segue o Modelo de Add-on oficial da NV Access e mantém as strings para
tradução com gettext.

```text
addon/
  globalPlugins/accesscription/
    core/        configuração, erros, tarefas, roteador, histórico, cifragem, texto
    providers/   cliente HTTP do llama-server e cliente do whisper.cpp (só localhost)
    runtime/     catálogo, downloads verificados e gerenciamento de processos
    tasks/       prompts, descrever, ditar, reescrever, perguntar, contexto
    audio/       gravador MCI e auxiliares de WAV
    imaging/     captura de tela e área de transferência
    ui/          paleta, painel de resultado, diálogos, fala, configurações
    prompts/     arquivos de prompt embutidos (pt, en)
  locale/pt/  manifesto traduzido
  doc/           documentação do usuário
tests/           testes unitários que rodam fora do NVDA
tools/           auxiliares de empacotamento
```

Execute os testes com:

```powershell
py -3.13 -m unittest discover -s tests -t .
```

Compile com SCons (caminho oficial):

```powershell
scons
```

Ou, sem o SCons instalado, crie o pacote instalável com o auxiliar:

```powershell
py -3.13 tools/build_addon.py
```

O pacote é gravado em `dist/`.

## Licença

O AccessCription é software livre sob a GNU General Public License, versão 2.
Consulte `COPYING.txt`.
