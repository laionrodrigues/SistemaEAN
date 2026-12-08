# Cadastro de impostos por GTIN — design curto

Data: 2026-12-08 · Status: aprovado ("sim, pode seguir")

## Por quê

Clientes mandam foto do código de barras. Hoje o operador lê o GTIN (GTIN Capture), procura o produto no sistema web da OrionTax e, se estiver cadastrado, copia os impostos e manda ao cliente. O objetivo é que o próprio GTIN Capture, ao ler o código, já mostre os impostos quando o produto estiver cadastrado.

## O que é

Um **cadastro de produtos com impostos dentro do GTIN Capture**, local em cada computador (`%APPDATA%\GTINCapturePro\catalogo_v10.json`).

- Campos (mesmos nomes do Sistema Integrador OrionTax): GTIN, descrição, NCM, CEST, CFOP, CST ICMS, alíquota ICMS, % redução BC, alíquota reduzida, cBenef, CST PIS, alíquota PIS, CST COFINS, alíquota COFINS, natureza da receita, CST IBS/CBS, cClassTrib, observação; mais quem cadastrou e quando.
- **Ao ler um GTIN** (F7, F8, Ctrl+F8, arrastar, confirmação): se cadastrado, abre o **painel de impostos** com botão **"Copiar impostos"** (texto pronto para o WhatsApp); se não, o status mostra "Produto não cadastrado" com acesso a **"Cadastrar"** (formulário com o GTIN preenchido). O GTIN continua indo para a área de transferência como hoje.
- **Lista principal:** marca `💲` nos GTINs com impostos cadastrados; duplo clique abre o painel (itens "⚠ conferir" continuam abrindo a conferência).
- **Botão "Cadastro de impostos"** na janela principal: importar e exportar planilha Excel (`.xlsx`), com as mesmas colunas, para começar o cadastro e trocar entre operadores.

## Não-objetivos (agora)

Consulta à SEFAZ, integração com o Sistema Integrador (F5 Sys) e com o Classificador, sugestão automática de impostos pela base GO/DF, cadastro compartilhado em rede.

## Anti-objetivos

- Mostrar impostos de outro produto (GTIN comparado pela forma normalizada de 14 dígitos).
- Perder cadastro (gravação atômica com `.bak`, mesmo esquema do histórico).
- Importar planilha que sobrescreva cadastro sem avisar.

## Decisões de quem constrói (minhas)

- Validação: GTIN válido; NCM 8 dígitos; CEST 7; CFOP 4; CSTs 2–3 dígitos; alíquotas numéricas 0–100 (aceita vírgula). Só GTIN, descrição e NCM são obrigatórios.
- Texto para o cliente: linhas só com os campos preenchidos, formato:
  ```
  Arroz Integral 1kg
  GTIN 7891234567890 · NCM 1006.30.21 · CEST 01.001.00
  ICMS: CST 20 · 19% (reduzida 12%) · CFOP 5102 · cBenef GO821003
  PIS: CST 01 · 1,65% | COFINS: CST 01 · 7,6%
  IBS/CBS: CST 000 · cClassTrib 000001
  Obs.: ...
  ```
- Importação: GTIN novo entra; GTIN existente com dados diferentes é **atualizado só se o operador confirmar** (o resumo mostra quantos novos, iguais e diferentes); linhas inválidas são listadas e ignoradas.
- Dependência nova: `openpyxl` (leitura/escrita de xlsx).
