# GTIN Capture Pro v10 — Design

Data: 2026-12-07 · Status: aprovado para implementação (usuário: "podemos começar")

## 1. Intenção e porquê

A ferramenta atual (GTIN Capture Pro 9.7 Oriontax) lê GTINs (códigos de barras EAN/UPC) de fotos de produtos enviadas por clientes pelo WhatsApp Web, para que o operador cole o GTIN no sistema interno. O supervisor pediu que ela fosse refeita porque **a leitura é imprecisa**. Só existe o `.exe`; não há código-fonte, então é uma reescrita do zero, usando a 9.7 como referência de comportamento.

As falhas relatadas são de dois tipos:

1. **Não encontra nada** na imagem.
2. **Encontra e devolve um número totalmente errado** (interferência da foto: preço, lote, texto da embalagem).

O tipo 2 é o mais grave: um GTIN errado que passa no dígito verificador entra na lista e é colado no sistema sem ninguém perceber.

Origem das imagens: **fotos de celular dos clientes**, sem padrão (ângulo, reflexo, embalagem curva, foco ruim), recomprimidas pelo WhatsApp e, no fluxo atual, lidas a partir de um print da tela do WhatsApp Web (miniatura reduzida).

Fluxo atual do operador: foto chega no WhatsApp Web → operador aperta **F8** → app lê → operador copia e **cola no sistema**.

## 2. Objetivos, não-objetivos, anti-objetivos

**Objetivos**
- Reduzir drasticamente leituras erradas (tipo 2). Meta: **zero GTIN errado aceito automaticamente** no conjunto de teste.
- Aumentar a taxa de leitura (tipo 1) em fotos ruins, medida contra a 9.7 no mesmo conjunto de imagens.
- Ler a **imagem original** (área de transferência), não só o print da tela.
- Manter o jeito de usar que os operadores já conhecem (janela flutuante, F8 / Ctrl+F8 / F9).
- Encurtar o fluxo: GTIN lido com confiança já vai para a área de transferência.
- Base de código modular e testável, com testes automatizados do motor de leitura.

**Não-objetivos (v10)**
- Integração direta com o sistema interno ou ERP (o operador continua colando).
- Extensão de navegador, app mobile, versão web.
- Ler outros tipos de código (QR, DataMatrix, Code128) além dos que carregam GTIN.
- Suporte a macOS/Linux.

**Anti-objetivos (falhou mesmo que "funcione")**
- Aceitar automaticamente um número que não foi confirmado pelas barras ou por OCR posicionado sob as barras.
- Gravar prints da tela inteira em disco (a 9.7 faz isso em `last_failed_capture.png`).
- Perder o histórico sem avisar.
- Ficar mais lenta que a 9.7 no caso comum (foto razoável lida em poucos segundos).

## 3. Restrições

- Windows 10/11, máquinas de operador (sem GPU assumida).
- Funciona **offline**: nada de serviços de OCR na nuvem (fotos de clientes não saem da máquina).
- Python 3.12 + bibliotecas já comprovadas na 9.7: OpenCV, zxing-cpp, RapidOCR (ONNX Runtime), mss, Pillow, Tkinter.
- Distribuição como executável Windows (PyInstaller, modo **onedir**, empacotado num instalador).

## 4. Abordagens consideradas

| Abordagem | Prós | Contras |
|---|---|---|
| **A. Desktop Python, reescrita modular (escolhida)** | Mesmas bibliotecas que já leem razoavelmente; melhor ecossistema de visão computacional/OCR; mantém o hábito dos operadores; dá para medir ganho com fotos reais | Instalador grande (~100 MB por causa do OCR) |
| B. Desktop C#/.NET | Executável menor, integração Windows nativa | Bibliotecas de barras/OCR mais fracas para fotos ruins — piora justamente o problema |
| C. Extensão de navegador para WhatsApp Web | Lê a foto original direto da conversa | Quebra quando o WhatsApp Web muda; pode violar política de extensões da empresa; não serve para outras origens |

Escolhida **A** pelo usuário, por atacar a imprecisão diretamente e preservar o fluxo atual.

## 5. Comportamento (o que o usuário vê)

Mantido da 9.7:
- **Janela flutuante** sempre no topo (logo Oriontax, botão "LER GTIN DA TELA", botão "Lista", status).
- **Janela principal** (abre pelo botão "Lista"): lista de GTINs capturados, contador, Copiar selecionados / Copiar todos / Remover / Limpar lista; tecla Delete remove.
- **F8**: lê a tela do monitor onde está o mouse, escondendo as janelas do app antes do print.
- **Ctrl+F8**: congela a tela e abre o seletor de área; lê só a área escolhida.
- **F9**: cancela a leitura em andamento.
- **Importar imagens** (png, jpg, jpeg, bmp, webp, tif, tiff), em lote. *(Decisão minha: em lote não há auto-cópia nem diálogo por imagem; leituras de confiança alta entram na lista, as de confiança média entram marcadas "⚠ conferir" e, ao dar duplo clique, abrem o diálogo de confirmação; as não lidas são listadas no resumo final. A importação é cancelável com F9.)*
- **Captura por Ctrl+C** de texto: se o texto copiado for um GTIN válido, entra na lista (opção liga/desliga, como hoje).
- Histórico persistente em `%APPDATA%\GTINCapturePro\`.
- Hotkeys via `RegisterHotKey`, com aviso se outro programa já usa a tecla.

Novo na v10:
- **Ler imagem copiada**: se a área de transferência contém uma **imagem** (ex.: "Copiar imagem" no WhatsApp Web), o app lê essa imagem em resolução cheia. Disparo: atalho **F7** e botão "Ler imagem copiada" na janela flutuante. *(Decisão minha: F7 por estar ao lado de F8; não detectar imagem automaticamente para não ler tudo que o operador copia.)*
- **Arrastar e soltar** arquivo de imagem na janela flutuante ou principal.
- **Auto-cópia**: leitura com confiança **alta** → GTIN vai direto para a área de transferência e para a lista; status mostra "GTIN copiado: 789…".
- **Confirmação** para confiança **média**: abre um pequeno diálogo com o **recorte do código** ampliado e o número lido (editável), botões Confirmar / Descartar. Só entra na lista e na área de transferência após confirmar.
- **Falha honesta**: confiança baixa ou nada encontrado → status "GTIN não identificado" e oferta de selecionar a área manualmente (como hoje), com a dica "Tente: clique direito na foto → Copiar imagem → F7".
- Mais de um GTIN distinto na mesma imagem → diálogo de escolha mostrando o recorte de cada um.

Esboço da janela flutuante:

```
┌ ORIONTAX ──────────── [Lista] ┐
│ [▥ LER DA TELA  F8]           │
│ [⧉ LER IMAGEM COPIADA  F7]    │
│ ● GTIN copiado: 7891234567895 │
│ F8 tela • Ctrl+F8 área • F9   │
└───────────────────────────────┘
```

## 6. Motor de leitura

### 6.1 Pipeline

1. **Entrada**: imagem (print, recorte, área de transferência, arquivo). Normaliza orientação EXIF, converte para RGB; imagens acima de ~40 MP são reduzidas antes de processar.
2. **Leitura direta** da imagem inteira com zxing-cpp (formatos EAN-13, EAN-8, UPC-A, UPC-E, ITF-14), em múltiplas escalas. Rápido e resolve fotos boas.
3. **Localização de candidatos**: detector de barras do OpenCV + localizador por gradiente (como a 9.7), em 0/90/180/270°, com supressão de sobreposições. Cada candidato vira um recorte com margem.
4. **Retificação do recorte**: endireitar pela orientação estimada das barras (rotação fina, não só múltiplos de 90°) e correção de perspectiva quando o detector devolver quadrilátero.
5. **Variações de pré-processamento** por recorte: ampliação (2×–4×), escala de cinza, CLAHE, unsharp, Otsu, limiar adaptativo, remoção de reflexo (normalização por fundo desfocado), leve dilatação/erosão horizontal. Cada variação vai ao zxing-cpp.
6. **Votação**: um GTIN lido pelas barras em ≥2 variações/escalas independentes é "alta confiança"; lido em 1 só é "média".
7. **OCR restrito (último recurso)**: só se o recorte tem barras localizadas e nenhuma leitura de barras válida. O OCR roda apenas numa faixa **imediatamente abaixo (e acima, para embalagens invertidas) da região das barras**, com largura ≈ largura das barras. Aceita apenas sequência de 8/12/13/14 dígitos com dígito verificador válido **e** comprimento horizontal compatível com a largura das barras. Resultado de OCR é sempre no máximo "média" (exige confirmação).
8. **Nunca** usa OCR na imagem inteira nem em região sem barras localizadas.

### 6.2 Confiança

| Nível | Critério | Ação |
|---|---|---|
| Alta | Barras, ≥2 leituras concordantes | Auto-cópia + lista |
| Média | Barras com 1 leitura, ou OCR restrito válido, ou barras e OCR discordam | Diálogo de confirmação com recorte |
| Baixa / nada | Nenhum candidato válido | "Não identificado" + seleção manual |

Se barras e OCR leem GTINs **diferentes** no mesmo recorte, prevalece o das barras, mas como "média".

### 6.3 Execução e cancelamento

- O motor roda em um **processo filho** (`multiprocessing`, processo de trabalho persistente que mantém o OCR carregado). A interface conversa com ele por fila.
- **Timeout** (padrão 13 s, como hoje) e **F9** encerram o processo filho de verdade (`terminate`) e o recriam em segundo plano. Nenhuma leitura “zumbi” continua consumindo CPU.
- Só uma leitura por vez; pedidos durante leitura são recusados com aviso (como hoje).
- O OCR é carregado na inicialização do processo filho (aquecimento), para a primeira leitura não ser lenta.

## 7. Dados, privacidade e erros

- **Coexistência com a 9.7** *(decisão minha)*: a v10 usa a mesma pasta, mas arquivos próprios (`history_v10.json`, `settings_v10.json`) e nunca altera o `history.json` da 9.7. Na primeira execução, importa uma única vez o `history.json` da 9.7 (formato extraído do binário: lista JSON de `{"code": str, "source": str}`), validando cada GTIN. Se a 9.7 estiver aberta, o registro das teclas falha e a v10 avisa no status (comportamento já previsto); o instalador pede para fechar a 9.7.
- **Formato do GTIN copiado** *(decisão minha, igual à 9.7)*: copia os dígitos exatamente como lidos (EAN-13 com 13, EAN-8 com 8, UPC-A com 12, ITF-14 com 14); UPC-E é expandido para UPC-A (12 dígitos). Duplicatas são comparadas pela forma normalizada em 14 dígitos (zeros à esquerda), para "0789…" e "789…" não entrarem duas vezes.
- `history_v10.json`: lista `{code, source, read_at, confidence}`. Gravação **atômica** (`.tmp` + `os.replace`) com cópia `.bak`. JSON corrompido na leitura → renomeia para `history.corrupt-<data>.json`, carrega o `.bak` se houver, e avisa no status. Nunca sobrescreve um arquivo que não conseguiu ler.
- **Nenhuma imagem é gravada em disco** por padrão. Existe um "modo diagnóstico" (desligado; ativado por flag no `settings.json`) que salva só o **recorte** de leituras falhas, por no máximo 7 dias.
- `settings.json`: timeout, hotkeys, captura por Ctrl+C ligada/desligada, modo diagnóstico.
- **Log** rotativo em `%APPDATA%\GTINCapturePro\logs\` (sem conteúdo de imagens nem da área de transferência; registra etapas, tempos e exceções).
- Captura por Ctrl+C de texto: aceita somente quando o texto copiado, sem espaços/pontos/hífens, é **exatamente** um GTIN (não extrai números de dentro de textos longos). Reduz falsos positivos da 9.7.

## 8. Estrutura do código

```
gtin_capture/
  engine/      gtin.py (validação), detect.py, preprocess.py, decode.py, ocr.py, pipeline.py, worker.py
  platform/    hotkeys.py, screen.py (mss), clipboard.py (texto e imagem via win32)
  storage/     history.py, settings.py
  ui/          app.py, floating.py, main_window.py, overlay.py, confirm_dialog.py
  main.py
tests/
  test_gtin.py, test_pipeline.py (imagens), fixtures/
tools/
  benchmark.py   # roda um conjunto de imagens na v10 e gera relatório
build/
  gtin_capture.spec, installer.iss
```

`engine/` não importa Tkinter e é testável isoladamente.

## 9. Qualidade e medição

- **Conjunto de teste sintético (início)**: não há fotos reais disponíveis. `tools/make_synthetic.py` gera imagens de códigos EAN-13/EAN-8/UPC-A/ITF-14 com GTINs aleatórios válidos, colados sobre fundos de embalagem com texto e **números-isca** (preço, lote, validade, outros números de 8–14 dígitos com dígito verificador válido — para exercitar o erro tipo 2), e degradações típicas de celular + WhatsApp: rotação, perspectiva, curvatura, desfoque, ruído, reflexo, baixa resolução, compressão JPEG forte e redução como miniatura de tela. Cada imagem sai com o GTIN correto em `labels.csv`. Semente fixa para reprodutibilidade; ~300 imagens em níveis de dificuldade (fácil / médio / difícil).
- **Conjunto real (depois)**: a v10 traz um botão "Salvar para teste" no diálogo de falha/confirmação, que grava a imagem e o GTIN correto (digitado pelo operador) numa pasta local de testes **fora** do projeto. Com o tempo isso vira o conjunto real; `benchmark.py` aceita qualquer pasta com `labels.csv`. Fotos de clientes não vão para o controle de versão.
- `tools/benchmark.py` mede, por imagem: lido certo / lido errado / não lido / confiança / tempo.
- **Linha de base da 9.7**: `tools/baseline_97.py` reimplementa o pipeline da 9.7 (mesmas bibliotecas e mesma lógica extraída do binário: localização OpenCV/gradiente → zxing → OCR na região, aceitando qualquer 8/12/13/14 dígitos válidos) para comparar no mesmo conjunto. Opcionalmente o usuário roda a 9.7 real via "Importar imagens" para conferir.
- **Critério de pronto**: 0 leituras erradas aceitas com confiança alta no conjunto sintético inteiro; taxa de leitura correta ≥ a da linha de base 9.7 em cada nível de dificuldade e superior no geral; tempo médio por imagem ≤ 5 s em máquina de operador. *(Decisão minha, até haver dados de uma máquina real: referência de PC modesto, 4 núcleos e 8 GB de RAM, sem GPU; o benchmark registra o hardware em que rodou.)*
- Com poucas imagens (~20), "0 erradas" prova pouco; por isso a regra de confiança alta começa rígida (≥2 leituras de barras concordantes em variações diferentes **e** nenhum outro GTIN válido no mesmo recorte) e só é afrouxada se o benchmark mostrar folga.
- Testes unitários para validação de GTIN e regras de confiança; testes de pipeline sobre as fixtures.

## 10. Distribuição

- PyInstaller **onedir** + instalador (Inno Setup), instalação por usuário em `%LOCALAPPDATA%\Programs`.
- Excluir dependências não usadas (Shapely, tqdm, engines OpenVINO/Paddle/PyTorch do RapidOCR, datasets do onnxruntime).
- Modelos do RapidOCR embutidos (sem download em tempo de execução).
- Assinatura digital do executável: recomendada; depende da empresa ter certificado de assinatura de código (fora do escopo técnico deste projeto).
- Ícone e logo Oriontax: reaproveitar os arquivos `oriontax.ico`, `oriontax_icon.png`, `oriontax_logo.png` extraídos da 9.7.
- Versão: **10.0 Oriontax**.

## 11. Deixado para quem constrói

- Escolha exata das variações de pré-processamento e escalas, guiada pelo benchmark.
- Limiares numéricos (margens de recorte, tamanho da faixa de OCR, tolerância de largura).
- Layout fino das janelas, mantendo a identidade visual (cores da 9.7).
- Método de leitura de imagem da área de transferência (Pillow `ImageGrab.grabclipboard()` ou win32 direto).
