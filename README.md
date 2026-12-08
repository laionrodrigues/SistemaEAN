# GTIN Capture Pro v10 — Oriontax

Lê GTINs (EAN-13, EAN-8, UPC-A, UPC-E, ITF-14) de fotos de produtos e deixa o número pronto para colar no sistema.

## Atalhos

| Tecla | O que faz |
|---|---|
| **F7** | Lê a **imagem copiada** (no WhatsApp Web: clique direito na foto → *Copiar imagem*). É a forma mais precisa: lê a foto na resolução original. |
| **F8** | Lê a tela do monitor onde está o mouse. |
| **Ctrl+F8** | Congela a tela e deixa você selecionar a área do código. |
| **F9** | Cancela a leitura em andamento (encerra o processo de leitura de verdade). |

Também dá para **arrastar** um arquivo de imagem para a janela, **importar** várias imagens de uma vez, ou **copiar com Ctrl+C** um GTIN em texto (opção liga/desliga).

## Como a leitura decide

- **Confiança alta** (barras lidas de forma consistente): o GTIN vai direto para a lista **e para a área de transferência** — é só colar.
- **Confiança média** (barras lidas uma vez só, ou números lidos por OCR): abre uma janela com o **recorte do código** e o número, para você conferir antes.
- **Nada encontrado**: a ferramenta avisa e oferece selecionar a área manualmente. Ela **nunca** pega um número qualquer da foto (preço, lote) — o OCR só olha a faixa logo abaixo/acima das barras.
- **Mais de um código** na imagem: você escolhe qual.
- Na **importação em lote**, nada é copiado automaticamente; leituras duvidosas entram marcadas **⚠ conferir** (duplo clique mostra o recorte para conferir). **Copiar todos** deixa de fora os itens ainda a conferir.
- Se outro programa estiver usando a área de transferência, a ferramenta avisa em vermelho que **não copiou** — nunca fica o GTIN anterior sem aviso.
- O tempo limite (13 s) conta a partir do início real da leitura.

## Cadastro de impostos

Cada computador guarda o seu próprio cadastro de impostos por GTIN.

- **GTIN já cadastrado**: ao ser lido e copiado, abre o painel **Impostos cadastrados** com NCM, CEST, ICMS, PIS/COFINS e IBS/CBS. **Copiar impostos** coloca o texto na área de transferência para colar na conversa do cliente. Na lista, os GTINs com cadastro aparecem com **$**.
- **GTIN sem cadastro**: a mensagem diz *sem impostos cadastrados*. **$ IMPOSTOS DO ÚLTIMO GTIN** (janela flutuante) ou um duplo clique na lista abre o formulário. **Consultar NCM no portal (GTIN copiado)** copia o GTIN e abre o portal do SVRS (`dfe-portal.svrs.rs.gov.br/Nfe/Gtin`, que exige conta gov.br). O operador traz de lá o NCM e a descrição, preenche os impostos e salva.
- Obrigatórios: GTIN, descrição e NCM (8 dígitos). CEST, CFOP, CSTs e cClassTrib são conferidos pelo número de dígitos. Alíquotas aceitam vírgula.
- **$ Impostos** (janela principal) → **Exportar planilha…** gera um `.xlsx` com todo o cadastro. **Importar planilha…** lê um `.xlsx` com as mesmas colunas (precisa ter pelo menos GTIN, descrição e NCM na primeira linha) e mostra antes quantos produtos são novos, iguais e diferentes. Os diferentes só são atualizados se você confirmar. Para levar o cadastro de um computador para outro, exporte num e importe no outro.
- A importação também aceita **JSON** (`.json`), com os mesmos nomes de campos da planilha. Formatos aceitos:
  - uma lista de produtos: `[{"gtin": "7891000315507", "descricao": "ARROZ 5KG", "ncm": "10063021", "icms_cst": "20", "icms_aliquota": 19}]`
  - a lista dentro de uma chave: `{"produtos": [ ... ]}`
  - um objeto com o GTIN como chave: `{"7891000315507": {"descricao": "ARROZ 5KG", "ncm": "10063021"}}`
  - impostos agrupados: `"icms": {"cst": "20", "aliquota": 19, "cfop": "5102"}`, `"pis": {"cst": "01", "aliquota": 1.65}`, `"ibs_cbs": {"cst": "000", "cClassTrib": "000001"}`

  O próprio `catalogo_v10.json` de outro computador também pode ser importado. Escreva GTIN, NCM e CSTs **entre aspas** para não perder zeros à esquerda (se vierem como número, os zeros são completados).
- No Excel, formate a coluna GTIN como **texto**. Se a coluna estiver como número, o GTIN também é aceito e os zeros à esquerda são completados. Valores com casas decimais são recusados, com o número da linha.

## Onde ficam os dados

`%APPDATA%\GTINCapturePro\`

- `catalogo_v10.json` (+ `.bak`): o cadastro de impostos deste computador.

- `history_v10.json` (+ `.bak`): a lista de GTINs. Na primeira execução, o histórico da 9.7 (`history.json`) é importado uma vez — o arquivo da 9.7 não é alterado.
- `settings_v10.json`: tempo limite (`timeout_s`, padrão 13), captura por Ctrl+C, modo diagnóstico, pasta de testes.
- `logs\gtin.log`: registro técnico (sem imagens nem conteúdo copiado).
- Nenhuma imagem é gravada, exceto quando você usa **Salvar para teste** (pasta que você escolhe) ou liga o **modo diagnóstico** (`"diagnostic_mode": true`; guarda só recortes que falharam, por 7 dias).

## Desenvolvimento

```powershell
py -3.12 -m venv $env:USERPROFILE\.venvs\gtin10
& $env:USERPROFILE\.venvs\gtin10\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
& $env:USERPROFILE\.venvs\gtin10\Scripts\python.exe -m pytest -q -m "not slow"
& $env:USERPROFILE\.venvs\gtin10\Scripts\python.exe -m gtin_capture.main
```

(O ambiente virtual fica fora da pasta do projeto porque caminhos longos estouram o limite de 260 caracteres do Windows.)

### Medir a precisão

```powershell
python tools\make_synthetic.py --out testdata\synthetic --n 300 --seed 1234
python tools\benchmark.py --data testdata\synthetic --engine v10 --report docs\benchmark-v10.md
python tools\benchmark.py --data testdata\synthetic --engine 97  --report docs\benchmark-97.md
```

`--engine 97` usa uma reimplementação da lógica da 9.7 (reconstruída do executável) para comparação.

### Montar um conjunto de fotos reais

Quando uma leitura falhar ou precisar de conferência, clique em **Salvar para teste**. A imagem e o GTIN correto vão para uma pasta escolhida por você (fora do projeto — são fotos de clientes, não vão para o Git), com `labels.csv`. Depois:

```powershell
python tools\benchmark.py --data C:\caminho\da\pasta --engine v10
```

### Gerar o executável e o instalador

```powershell
powershell -ExecutionPolicy Bypass -File build\build.ps1
```

O script testa tudo, gera o executável, **confere o executável lendo uma foto difícil pelo OCR** (`GTINCapturePro.exe --selftest foto.jpg resultado.json`) e só então monta o instalador.

Saída em `%LOCALAPPDATA%\gtin-build\dist\` (caminho curto de propósito): `GTINCapturePro\` (pasta pronta para uso) e, se o Inno Setup 6 estiver instalado, `GTINCapturePro-10.0-setup.exe`. Se as variáveis `SIGN_CERT`/`SIGN_PASS` apontarem para um certificado de assinatura de código, o executável e o instalador são assinados.
