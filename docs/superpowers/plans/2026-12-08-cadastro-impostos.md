# Cadastro de impostos por GTIN — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ao ler um GTIN, o GTIN Capture mostra os impostos do produto se ele estiver no cadastro local; permite cadastrar, editar, importar e exportar.

**Architecture:** `storage/catalog.py` (dados + JSON atômico), `storage/catalog_xlsx.py` (planilha), `ui/tax_text.py` (texto para o cliente), `ui/tax_panel.py` e `ui/product_form.py` (janelas Tk). O `Controller` ganha `lookup`; o `GTINApp` abre o painel depois de copiar.

**Tech Stack:** Python 3.12, Tkinter, openpyxl, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-cadastro-impostos-design.md`

## Global Constraints

- Arquivo: `data_dir()/catalogo_v10.json`, gravação com `atomic_write_text` (cria `.bak`).
- Chave de busca: `normalize14(gtin)`.
- Obrigatórios: GTIN válido, descrição, NCM 8 dígitos. Opcionais validados: CEST 7, CFOP 4, CSTs 2–3 dígitos, alíquotas 0–100 (aceita vírgula).
- Textos de UI em português; nenhum dado sai do computador.

## Review Focus

1. Planilha com GTIN/NCM vindos do Excel como número (zeros à esquerda perdidos, "7.89E+12") → aceitar int e recuperar zeros do NCM; GTIN em notação científica é recusado com mensagem. → Task 3.
2. Catálogo corrompido ou bloqueado → mesmo comportamento do histórico (não sobrescreve, avisa). → Task 1.
3. Alíquota "1,65" e "1.65" → mesmo valor; "abc" → erro claro. → Task 1.
4. UPC-A lido com 13 dígitos e cadastrado com 12 → encontra. → Task 1.
5. Painel aberto e nova leitura chega → painel atualiza para o novo GTIN, não empilha janelas. → Task 5.

---

### Task 1: Catálogo

**Files:** Create `gtin_capture/storage/catalog.py`; Test `tests/test_catalog.py`

**Produces:**
- `FIELDS: tuple[str, ...]` = ("gtin","descricao","ncm","cest","cfop","icms_cst","icms_aliquota","percentual_redbc","icms_aliquota_reduzida","cbenef","pis_cst","pis_aliquota","cofins_cst","cofins_aliquota","natureza_receita","cst_ibs_cbs","c_class_trib","observacao")
- `@dataclass Product` com esses campos (str, "" = vazio) + `cadastrado_por: str`, `atualizado_em: str`.
- `validate(data: dict) -> tuple[Product | None, list[str]]` — normaliza (tira pontos de NCM/CEST, troca vírgula por ponto nas alíquotas) e devolve erros em português.
- `class Catalog`: `load() -> list[str]` (avisos), `get(gtin) -> Product | None`, `upsert(p: Product) -> None`, `delete(gtin)`, `all() -> list[Product]`, `save() -> bool`, `save_disabled: bool`, `__contains__(gtin)`.

- [ ] Testes: `test_validate_required`, `test_validate_normalizes` (NCM "1006.30.21"→"10063021", "1,65"→"1.65"), `test_validate_rejects_bad_aliquota`, `test_roundtrip_and_bak`, `test_get_by_normalized_gtin` (cadastra "036000291452", busca "0036000291452"), `test_corrupt_file_not_overwritten`, `test_locked_file_disables_save`.
- [ ] RED → implementar → GREEN → commit `feat: local tax catalog`.

### Task 2: Texto para o cliente

**Files:** Create `gtin_capture/ui/tax_text.py`; Test `tests/test_tax_text.py`

**Produces:** `format_taxes(p: Product) -> str` no formato do spec; NCM como `1006.30.21`, CEST como `01.001.00`; alíquotas com vírgula; linhas omitidas quando vazias; "reduzida X%" só se houver.

- [ ] Testes `test_full_text` (texto exato do exemplo do spec) e `test_minimal_text` (só GTIN, descrição, NCM).
- [ ] RED → implementar → GREEN → commit.

### Task 3: Planilha (importar/exportar)

**Files:** Create `gtin_capture/storage/catalog_xlsx.py`; Test `tests/test_catalog_xlsx.py`; add `openpyxl==3.1.5` em requirements.

**Produces:**
- `export_xlsx(products: list[Product], path: Path) -> None` (cabeçalho = FIELDS, tudo como texto).
- `@dataclass ImportPreview(new: list[Product], same: int, changed: list[tuple[Product, Product]], errors: list[str])`
- `read_xlsx(path: Path, catalog: Catalog) -> ImportPreview` (cabeçalhos sem acento/maiúsculas; células numéricas: NCM int → `zfill(8)`, GTIN int → str; GTIN float/notação científica → erro "Linha N: GTIN em formato numérico, formate a coluna como texto").
- `apply_import(preview, catalog, include_changed: bool, actor: str) -> int`.

- [ ] Testes: `test_export_then_import_roundtrip`, `test_preview_counts_new_same_changed`, `test_numeric_ncm_recovers_zero`, `test_scientific_gtin_rejected`, `test_apply_without_changed_keeps_old`.
- [ ] RED → implementar → GREEN → commit.

### Task 4: Controller e integração com leitura

**Files:** Modify `gtin_capture/ui/controller.py`; Test `tests/test_controller.py`

**Produces:** `Controller(..., catalog: Catalog | None = None)`; `lookup(code) -> Product | None`; `Copied` ganha `product: Product | None = None` preenchido por `_accept`/`review`; status quando não cadastrado: `"GTIN copiado: X · sem impostos cadastrados"`.

- [ ] Testes: `test_copied_carries_product`, `test_not_registered_status`.
- [ ] RED → implementar → GREEN → commit.

### Task 5: Janelas e ligação no app

**Files:** Create `gtin_capture/ui/tax_panel.py`, `gtin_capture/ui/product_form.py`; Modify `ui/app.py`, `ui/main_window.py`, `build/gtin_capture.spec` (nada a mudar se openpyxl for detectado — verificar).

- `TaxPanel(master, product, on_copy, on_edit)` com `show(product)` reutilizável (uma janela só); `ProductForm(master, initial: dict) .result -> dict | None` com validação ao salvar (mostra erros de `validate`).
- App: após `Copied` (e confirmações), se `product` → `TaxPanel.show`; se não → status com link "Cadastrar" (botão no painel flutuante "Cadastrar impostos" que abre o form com o último GTIN). Lista: prefixo `💲` para cadastrados; duplo clique abre painel (ou conferência se "conferir"). Botão "Cadastro de impostos…" com Importar/Exportar.
- [ ] Teste `test_panel_reused_for_new_gtin` (Task 5 review focus) via `TaxPanel` com Tk real oculto (`withdraw`), se ambiente permitir; senão ruling.
- [ ] Smoke manual: cadastrar, ler, copiar, importar/exportar.
- [ ] Commit.

### Task 6: Verificação final

- [ ] Suíte completa; build oficial (`build/build.ps1`) com autoteste; revisão independente; README (seção "Cadastro de impostos").
