# GTIN Capture Pro v10 — Plano de Implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reescrever o GTIN Capture Pro como v10 com motor de leitura preciso (sem aceitar GTIN errado automaticamente), leitura da imagem copiada, auto-cópia e base testável.

**Architecture:** Pacote Python `gtin_capture/` em quatro camadas: `engine/` (visão computacional pura, sem Tk, roda num processo filho), `platform/` (Win32: hotkeys, tela, área de transferência), `storage/` (histórico e configurações em JSON atômico) e `ui/` (Tkinter). Ferramentas em `tools/` geram um conjunto sintético rotulado e medem v10 contra uma reimplementação da lógica da 9.7.

**Tech Stack:** Python 3.12, opencv-contrib-python-headless, zxing-cpp, rapidocr + onnxruntime, numpy, Pillow, mss, Tkinter, pytest, PyInstaller (onedir), Inno Setup.

**Spec:** `docs/superpowers/specs/2026-12-07-gtin-capture-v10-design.md`

## Global Constraints

- Windows 10/11, sem GPU; tudo offline (nenhuma chamada de rede em tempo de execução; modelos do RapidOCR embutidos).
- `engine/` nunca importa `tkinter` nem módulos de `ui/`/`platform/`.
- Formatos aceitos: EAN-13, EAN-8, UPC-A, UPC-E (expandido para UPC-A 12 dígitos), ITF-14. Comprimentos válidos de GTIN: 8, 12, 13, 14.
- Código copiado = dígitos como lidos (UPC-E → UPC-A). Duplicata = mesma forma normalizada em 14 dígitos.
- Confiança alta = ≥2 leituras de barras concordantes em variações/escalas diferentes **e** nenhum outro GTIN válido no mesmo recorte. OCR nunca passa de média. OCR nunca roda fora da faixa acima/abaixo de barras localizadas.
- Imagens > 40 MP são reduzidas antes de processar.
- Timeout padrão 13 s; F9 e timeout encerram o processo do motor (`terminate`) e o recriam.
- Hotkeys: F7 ler imagem copiada, F8 tela, Ctrl+F8 área, F9 cancelar.
- Dados em `%APPDATA%\GTINCapturePro\`: `history_v10.json` (+ `.bak`), `settings_v10.json`, `logs\`. Nunca escrever no `history.json` da 9.7. Nenhuma imagem gravada em disco, exceto "Salvar para teste" (pasta escolhida pelo usuário, fora do projeto) e modo diagnóstico (só recortes, 7 dias).
- Textos de UI em português; versão exibida "v10.0 Oriontax"; título "GTIN Capture Pro".
- Fotos de clientes nunca vão para o controle de versão (`.gitignore` cobre `testdata/real/`).

## Review Focus

1. **Números-isca com dígito válido perto do código** (preço/lote impressos ao lado): nunca podem sair com confiança alta, nem vencer a leitura das barras. → teste em Task 6 e Task 7.
2. **Código de cabeça para baixo** (números acima das barras na imagem): barras devem ler; OCR deve procurar também acima. → teste em Task 7.
3. **Área de transferência com algo que não é imagem** (texto, lista de arquivos do Explorer, imagem gigante): F7 deve dizer "Nenhuma imagem copiada" ou ler o primeiro arquivo de imagem, nunca travar. → teste em Task 10.
4. **Monitor secundário à esquerda/acima do principal (coordenadas negativas)**: F8 e Ctrl+F8 devem capturar o monitor sob o mouse e recortar a área certa. → teste em Task 10.
5. **Histórico impossível de gravar** (arquivo bloqueado por OneDrive/antivírus): a lista continua na memória, status avisa, nada é perdido no próximo salvamento bem-sucedido. → teste em Task 9.

---

### Task 1: Projeto, validação de GTIN

**Files:**
- Create: `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.gitignore`, `gtin_capture/__init__.py` (`__version__ = "10.0"`), `gtin_capture/engine/__init__.py`, `gtin_capture/engine/gtin.py`
- Test: `tests/test_gtin.py`

**Interfaces:**
- Produces:
  - `is_valid_gtin(code: str) -> bool` — só dígitos, comprimento em {8,12,13,14}, dígito verificador GS1 correto.
  - `normalize14(code: str) -> str` — zeros à esquerda até 14.
  - `expand_upce(code: str) -> str | None` — UPC-E (8 dígitos com sistema 0/1) → UPC-A 12 dígitos; `None` se inválido.
  - `clean_clipboard_text(text: str) -> str | None` — remove espaços, `.`, `-`; retorna o código só se o restante for exatamente um GTIN válido.

- [ ] **Step 1:** `git init`; `.gitignore` com `.venv/`, `__pycache__/`, `dist/`, `build/out/`, `testdata/`, `*.log`. Criar venv e instalar: `requirements.txt` = `opencv-contrib-python-headless`, `zxing-cpp`, `rapidocr`, `onnxruntime`, `numpy`, `pillow`, `mss`, `pywin32`; `requirements-dev.txt` = `pytest`, `pyinstaller`.
- [ ] **Step 2: Write the failing tests**

```python
def test_valid_lengths():
    assert is_valid_gtin("7891000315507")      # EAN-13
    assert is_valid_gtin("96385074")           # EAN-8
    assert is_valid_gtin("036000291452")       # UPC-A
    assert is_valid_gtin("17891000315504")     # GTIN-14
def test_invalid():
    for c in ["7891000315508", "1234567", "789100031550", "78910003155a7", "", "123456789012345"]:
        assert not is_valid_gtin(c)
def test_normalize14():
    assert normalize14("036000291452") == "00036000291452"
    assert normalize14("036000291452") == normalize14("0036000291452")
def test_expand_upce():
    assert expand_upce("04252614") == "042100005264"
    assert expand_upce("24252614") is None
def test_clipboard_text():
    assert clean_clipboard_text(" 789.1000.315-507 ") == "7891000315507"
    assert clean_clipboard_text("Pedido 7891000315507 ok") is None
    assert clean_clipboard_text("7891000315508") is None
```

- [ ] **Step 3:** `python -m pytest tests/test_gtin.py -v` → FAIL (import error).
- [ ] **Step 4:** Implementar as quatro funções em `gtin_capture/engine/gtin.py`.
- [ ] **Step 5:** `python -m pytest tests/test_gtin.py -v` → PASS.
- [ ] **Step 6:** Commit `feat: project setup and GTIN validation`.

---

### Task 2: Gerador de conjunto sintético

**Files:**
- Create: `tools/barcode_render.py`, `tools/make_synthetic.py`
- Test: `tests/test_synthetic.py`

**Interfaces:**
- Consumes: `is_valid_gtin`, `expand_upce` (Task 1).
- Produces:
  - `render_barcode(code: str, fmt: Literal["EAN13","EAN8","UPCA","ITF14"], module_px: int = 3, with_text: bool = True) -> PIL.Image.Image` — encoder próprio em numpy (tabelas L/G/R do EAN, ITF com barras de proteção); texto legível abaixo das barras.
  - `make_dataset(out_dir: Path, n: int = 300, seed: int = 1234) -> None` — grava `out_dir/<id>.jpg` e `out_dir/labels.csv` com colunas `file,gtin,format,difficulty,decoys,upside_down` (`gtin` vazio = sem código).
  - CLI: `python tools/make_synthetic.py --out testdata/synthetic --n 300 --seed 1234`.

Composição de cada imagem (o implementador escolhe as faixas numéricas exatas): fundo de "embalagem" (cor/gradiente + blocos de texto aleatórios), código colado, 0–3 **números-isca** (8–14 dígitos, metade com dígito verificador válido) desenhados próximos ao código, depois degradações por nível:
- fácil: rotação ±10°, desfoque leve, JPEG q≥70.
- médio: rotação livre, perspectiva, ruído, reflexo elíptico, JPEG q 40–70.
- difícil: curvatura cilíndrica, desfoque forte, redução para miniatura (lado maior 300–500 px) e reampliação, JPEG q 20–40.
Distribuição: 40% fácil, 35% médio, 25% difícil; 5% sem código; 10% de cabeça para baixo; mistura de formatos com predominância EAN-13 (~70%).

- [ ] **Step 1: Write the failing tests**

```python
def test_render_decodes_clean():
    import zxingcpp, numpy as np
    for code, fmt in [("7891000315507","EAN13"),("96385074","EAN8"),("036000291452","UPCA"),("17891000315504","ITF14")]:
        res = zxingcpp.read_barcodes(np.asarray(render_barcode(code, fmt)))
        assert any(r.text.lstrip("0") == code.lstrip("0") for r in res)
def test_dataset_labels(tmp_path):
    make_dataset(tmp_path, n=20, seed=1)
    rows = list(csv.DictReader(open(tmp_path/"labels.csv", encoding="utf-8")))
    assert len(rows) == 20
    assert all((tmp_path/r["file"]).exists() for r in rows)
    assert all(r["gtin"] == "" or is_valid_gtin(r["gtin"]) for r in rows)
def test_dataset_deterministic(tmp_path):
    make_dataset(tmp_path/"a", n=5, seed=7); make_dataset(tmp_path/"b", n=5, seed=7)
    assert (tmp_path/"a/labels.csv").read_text() == (tmp_path/"b/labels.csv").read_text()
```

- [ ] **Step 2:** Rodar → FAIL.
- [ ] **Step 3:** Implementar `render_barcode` e `make_dataset`.
- [ ] **Step 4:** Rodar → PASS. Gerar `testdata/synthetic` (300) e olhar 10 imagens de cada nível para conferir que parecem fotos ruins de celular, não ruído impossível.
- [ ] **Step 5:** Commit `feat: synthetic labeled barcode dataset generator`.

---

### Task 3: Tipos do motor, linha de base 9.7 e benchmark

**Files:**
- Create: `gtin_capture/engine/types.py`, `tools/baseline_97.py`, `tools/benchmark.py`
- Test: `tests/test_benchmark.py`

**Interfaces:**
- Produces (`engine/types.py`):

```python
Confidence = Literal["high", "medium"]
@dataclass
class Read:
    code: str                 # dígitos como lidos (UPC-E já expandido)
    method: Literal["barcode", "ocr"]
    confidence: Confidence
    box: tuple[int, int, int, int]   # x1, y1, x2, y2 na imagem de entrada
    crop_png: bytes           # recorte do código (PNG), para o diálogo
@dataclass
class ScanResult:
    status: Literal["ok", "ambiguous", "not_found", "cancelled", "timeout", "error"]
    reads: list[Read]         # ok: 1 item; ambiguous: ≥2 GTINs distintos
    elapsed: float
    message: str = ""
```

- `tools/baseline_97.py`: `scan_97(image: Image.Image) -> str | None` — reimplementa a 9.7: localização OpenCV `BarcodeDetector` + gradiente em 0/90/180/270 → zxing em variações (cinza, unsharp, CLAHE, Otsu, adaptativo, zoom) → se falhar, RapidOCR no recorte e `extract_gtins` por regex `(?<!\d)(?:\d[\s.\-]*){8,14}(?!\d)` aceitando o primeiro 8/12/13/14 válido.
- `tools/benchmark.py`: `run(dataset: Path, scanner: Callable[[Image.Image], ScanResult | str | None]) -> dict` e CLI `python tools/benchmark.py --data testdata/synthetic --engine v10|97 [--report out.md]`. Classifica cada imagem: `correct_high`, `correct_medium`, `wrong_high`, `wrong_medium`, `not_found`, `ambiguous`; agrega por `difficulty`; tempo médio/p95; grava hardware (`platform.processor()`, núcleos, RAM). Para 9.7, toda leitura conta como "high" (ela aceita sem confirmar).

- [ ] **Step 1: Failing test** — `test_benchmark_counts`: dataset de 3 linhas em `tmp_path` e scanners falsos retornando certo/errado/None; assert contagens `{"correct_high":1,"wrong_high":1,"not_found":1}` e chaves por dificuldade.
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar. **Step 4:** Rodar → PASS.
- [ ] **Step 5:** `python tools/benchmark.py --data testdata/synthetic --engine 97 --report docs/benchmark-97.md` e guardar o relatório (é a linha de base).
- [ ] **Step 6:** Commit `feat: engine result types, 9.7 baseline and benchmark`.

---

### Task 4: Localização e retificação de candidatos

**Files:**
- Create: `gtin_capture/engine/detect.py`, `gtin_capture/engine/preprocess.py`
- Test: `tests/test_detect.py`

**Interfaces:**
- Produces:
  - `prepare(image: Image.Image) -> np.ndarray` — EXIF transpose, RGB, reduz se > 40 MP; devolve BGR uint8.
  - `@dataclass Candidate(quad: np.ndarray  # 4x2 float32, ordem tl,tr,br,bl na imagem, angle: float, score: float)`
  - `find_candidates(img: np.ndarray, cancel: Callable[[], bool], max_candidates: int = 6) -> list[Candidate]` — OpenCV `BarcodeDetector.detectMulti` + localizador por gradiente Sobel (com estimativa de ângulo fino por `minAreaRect`), supressão por IoU, ordenado por score.
  - `rectify(img: np.ndarray, cand: Candidate, margin: float = 0.15) -> np.ndarray` — warp de perspectiva para barras verticais, com margem; inclui faixa de texto abaixo **e** acima (≥ 35% da altura das barras cada lado).
  - `variants(crop: np.ndarray) -> Iterator[tuple[str, np.ndarray]]` — nome + imagem: original, escalas 2×/3× (e 4× se lado menor < 120 px), cinza, CLAHE, unsharp, Otsu, adaptativo, normalização de reflexo (divisão por fundo desfocado), fechamento morfológico horizontal. Ordem do mais barato ao mais caro.

- [ ] **Step 1: Failing tests**
  - `test_finds_rotated_code`: código EAN-13 renderizado (Task 2), colado em fundo 1600×1200 e rotacionado 37° → algum candidato cujo quad contém o centro do código.
  - `test_rectify_makes_bars_vertical`: após `rectify`, a variância das colunas da projeção vertical é maior que a das linhas (barras verticais).
  - `test_no_candidate_on_plain_text`: imagem só com texto e números → `find_candidates` retorna lista vazia ou só candidatos com score abaixo do limiar (documentar o limiar como constante `MIN_SCORE`).
  - `test_cancel_stops`: `cancel` retornando True → retorna `[]` sem processar todas as rotações.
  - `test_huge_image_downscaled`: imagem 9000×6000 → `prepare` devolve ≤ 40 MP.
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar. **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat: barcode candidate detection and rectification`.

---

### Task 5: Decodificação por barras com votação

**Files:**
- Create: `gtin_capture/engine/decode.py`
- Test: `tests/test_decode.py`

**Interfaces:**
- Consumes: `variants`, `rectify`, `is_valid_gtin`, `expand_upce`.
- Produces:
  - `decode_whole(img: np.ndarray, cancel) -> dict[str, int]` — zxing na imagem inteira em 1×/0.5×/2×; retorna `{codigo: votos}`.
  - `decode_crop(crop: np.ndarray, cancel) -> dict[str, int]` — zxing (`formats` EAN13|EAN8|UPCA|UPCE|ITF, `try_rotate=True`, `try_downscale=True`) em cada variação; cada variação que lê vale 1 voto por código; UPC-E expandido; ITF só aceito com 14 dígitos válidos; códigos inválidos descartados.
  - `barcode_confidence(votes: dict[str, int]) -> tuple[str, Confidence] | None` — se 1 código com ≥2 votos e nenhum outro código → `(code,"high")`; se 1 código com 1 voto, ou o mais votado tem rival → `(mais votado,"medium")`; vazio → `None`.

- [ ] **Step 1: Failing tests**
  - `test_confidence_rules`: `{"7891000315507":3}`→high; `{"7891000315507":1}`→medium; `{"7891000315507":3,"96385074":1}`→medium com o 789…; `{}`→None.
  - `test_decode_clean_crop_high`: código renderizado limpo → `barcode_confidence(decode_crop(...))` == `(code,"high")`.
  - `test_itf_wrong_length_ignored`: ITF com 6 dígitos renderizado → não aparece nos votos.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** Commit `feat: barcode decoding with variant voting`.

---

### Task 6: OCR restrito à faixa do código

**Files:**
- Create: `gtin_capture/engine/ocr.py`
- Test: `tests/test_ocr.py`

**Interfaces:**
- Produces:
  - `get_engine() -> RapidOCR` — singleton preguiçoso, modelos embutidos; nunca baixa nada (falha clara se faltarem).
  - `ocr_band(rectified: np.ndarray, bars_box: tuple[int,int,int,int], cancel) -> str | None` — roda OCR somente nas faixas abaixo e acima de `bars_box` (altura ≈ 35% da altura das barras, largura = largura das barras ± 10%), cada uma também girada 180°. Junta os dígitos de caixas de texto alinhadas na mesma linha; aceita só se: comprimento 8/12/13/14, `is_valid_gtin`, e a largura do texto ocupa 60–115% da largura das barras. Mais de um candidato aceito distinto → `None`.

- [ ] **Step 1: Failing tests** (marcados `@pytest.mark.ocr`, pulados se modelos ausentes)
  - `test_reads_digits_below_bars`: código renderizado com texto, barras propositalmente apagadas (retângulo branco sobre 60% das barras) → retorna o GTIN.
  - `test_ignores_decoy_outside_band`: número-isca válido desenhado à direita do código, fora da faixa → resultado é o GTIN do código, nunca a isca.
  - `test_short_text_rejected`: só "R$ 12,90" na faixa → `None`.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** Commit `feat: OCR restricted to barcode digit band`.

---

### Task 7: Pipeline e processo do motor

**Files:**
- Create: `gtin_capture/engine/pipeline.py`, `gtin_capture/engine/worker.py`
- Test: `tests/test_pipeline.py`, `tests/test_worker.py`

**Interfaces:**
- Consumes: Tasks 3–6.
- Produces:
  - `scan(image: Image.Image, mode: Literal["full","region"], cancel: Callable[[], bool]) -> ScanResult`
    1. `prepare`; 2. `decode_whole` — se `barcode_confidence` = high, retorna ok; 3. `find_candidates` (em `region`, a seleção inteira é o primeiro candidato); 4. por candidato: `rectify` → `decode_crop` → `barcode_confidence`; se nada, `ocr_band` → `Read(method="ocr", confidence="medium")`; se barras e OCR divergem, fica o das barras como medium; 5. junta por `normalize14`: 0 → `not_found`; 1 → `ok`; ≥2 GTINs distintos → `ambiguous`. Cancelamento verificado entre etapas → `cancelled`.
  - `EngineWorker` (`multiprocessing`, contexto `spawn`):
    - `start() -> None` — sobe processo persistente; ele pré-carrega o OCR (aquecimento).
    - `submit(job_id: int, image_png: bytes, mode: str) -> None`
    - `poll() -> tuple[int, ScanResult] | None` — não bloqueante.
    - `cancel(reason: Literal["cancelled","timeout"]) -> None` — `terminate()` + `join(2)` + novo processo; o job atual é respondido com `ScanResult(status=reason)`.
    - `busy: bool`, `stop() -> None`.

- [ ] **Step 1: Failing tests**
  - `test_scan_clean_high`: imagem fácil do gerador → `ok`, 1 read, high, código correto.
  - `test_decoy_never_high`: imagem com código **ilegível** (barras borradas a ponto de zxing falhar) + isca válida ao lado → resultado nunca contém a isca; se houver read, é `medium`.
  - `test_upside_down`: código girado 180° → `ok` com o código correto.
  - `test_two_codes_ambiguous`: dois códigos diferentes na mesma imagem → `ambiguous` com 2 reads.
  - `test_blank_not_found`: imagem sem código → `not_found`, sem OCR executado (mockar `ocr_band` e assert não chamado).
  - `test_worker_cancel_kills` (worker): job com `scan` substituído por um que dorme 60 s (via variável de ambiente de teste lida no processo filho) → `cancel("timeout")` → `poll()` devolve `timeout` em < 3 s e o próximo job normal funciona.
  - **Benchmark gate:** `tests/test_pipeline.py::test_benchmark_gate` (marcado `slow`): gera 100 imagens (seed 99) e afirma `wrong_high == 0`.
- [ ] **Step 2–4:** FAIL → implementar → PASS.
- [ ] **Step 5:** `python tools/benchmark.py --data testdata/synthetic --engine v10 --report docs/benchmark-v10.md`. Ajustar variações/limiares até: `wrong_high == 0`; correto (high+medium) ≥ linha de base 9.7 em cada dificuldade e maior no total; tempo médio ≤ 5 s. Registrar números finais no relatório.
- [ ] **Step 6:** Commit `feat: scan pipeline and killable engine worker`.

---

### Task 8: Configurações e log

**Files:**
- Create: `gtin_capture/storage/paths.py`, `gtin_capture/storage/settings.py`, `gtin_capture/storage/logsetup.py`
- Test: `tests/test_settings.py`

**Interfaces:**
- Produces:
  - `data_dir() -> Path` — `%APPDATA%\GTINCapturePro` (cria); sobrescrevível pela env `GTIN_DATA_DIR` para testes.
  - `@dataclass Settings(timeout_s: int = 13, clipboard_text_capture: bool = True, diagnostic_mode: bool = False, test_save_dir: str = "")`, `load_settings() -> Settings`, `save_settings(s: Settings) -> None` — `settings_v10.json`, gravação atômica; chaves desconhecidas ignoradas, ausentes = padrão, JSON inválido = padrão + log.
  - `setup_logging() -> None` — `logs\gtin.log`, `RotatingFileHandler` 1 MB × 5; nunca registra conteúdo de imagem/área de transferência.
  - `atomic_write_text(path: Path, text: str) -> None` (em `paths.py`) — escreve `.tmp`, `os.replace`; antes, copia o arquivo existente para `.bak`.
- [ ] **Steps:** testes `test_defaults_when_missing`, `test_roundtrip`, `test_invalid_json_defaults`, `test_atomic_write_keeps_bak` → FAIL → implementar → PASS → commit `feat: settings, logging and atomic writes`.

---

### Task 9: Histórico

**Files:**
- Create: `gtin_capture/storage/history.py`
- Test: `tests/test_history.py`

**Interfaces:**
- Consumes: `data_dir`, `atomic_write_text`, `is_valid_gtin`, `normalize14`.
- Produces:
  - `@dataclass Record(code: str, source: str, read_at: str, confidence: str)` — `source` ∈ "F8", "Ctrl+F8", "F7", "Importação", "Ctrl+C", "Arrastar", "9.7"; `read_at` ISO 8601 local.
  - `class History`: `load() -> list[str]` (avisos para o status), `add(rec: Record) -> bool` (False se duplicata por `normalize14`), `remove(codes: list[str])`, `clear()`, `records: list[Record]`, `save() -> bool` (False se falhou; mantém em memória e tenta de novo no próximo `save`).
  - Regras de `load`: lê `history_v10.json`; se corrompido → renomeia para `history.corrupt-YYYYMMDD-HHMMSS.json`, tenta `.bak`, aviso "Histórico corrompido; recuperado do backup." ou "…; começando vazio (arquivo preservado)". Se `history_v10.json` não existe e `history.json` (9.7) existe → importa itens `{"code","source"}` válidos com `source="9.7"`, confiança "high", grava v10 e **não toca** no arquivo 9.7.
- [ ] **Step 1: Failing tests** — `test_import_97_once` (e arquivo 9.7 inalterado byte a byte), `test_duplicate_normalized` (`036000291452` e `0036000291452`), `test_corrupt_recovers_bak`, `test_corrupt_no_bak_preserves_file`, `test_save_failure_keeps_memory` (patch `os.replace` para lançar `PermissionError` → `save()` False, `records` intacto; segundo `save()` sem patch grava tudo).
- [ ] **Step 2–4:** FAIL → implementar → PASS. **Step 5:** Commit `feat: atomic history with 9.7 import`.

---

### Task 10: Plataforma Windows (hotkeys, tela, área de transferência)

**Files:**
- Create: `gtin_capture/platform/hotkeys.py`, `gtin_capture/platform/screen.py`, `gtin_capture/platform/clipboard.py`
- Test: `tests/test_platform.py` (pula fora do Windows)

**Interfaces:**
- Produces:
  - `HotkeyManager(event_queue: queue.Queue[str])`: `start() -> list[str]` (erros, ex. "F8 já está registrado por outro programa ou por outra instância do GTIN Capture."), `stop()`. Thread própria com `RegisterHotKey` + `MOD_NOREPEAT`; eventos `"clipboard_image"` (F7), `"scan_screen"` (F8), `"scan_region"` (Ctrl+F8), `"cancel"` (F9).
  - `monitor_at(monitors: list[dict], x: int, y: int) -> dict` — puro (testável); fallback monitor 1.
  - `grab_monitor_under_pointer() -> tuple[Image.Image, dict]` — mss; não esconde janelas (isso é da UI).
  - `get_clipboard_text() -> str | None`, `set_clipboard_text(text: str) -> None`.
  - `get_clipboard_image() -> Image.Image | None` — `PIL.ImageGrab.grabclipboard()`; se lista de arquivos, abre o primeiro com extensão suportada; outra coisa → `None`; nunca lança.
- [ ] **Step 1: Failing tests** — `test_monitor_negative_coords` (monitores `[{"left":-1920,"top":0,"width":1920,"height":1080},{"left":0,...}]`, ponto (-500,300) → o da esquerda), `test_clipboard_text_roundtrip`, `test_clipboard_image_none_when_text` (põe texto → `None`), `test_clipboard_file_list` (patch `grabclipboard` devolvendo `["a.txt", str(png)]` → imagem), `test_hotkey_conflict_message` (patch `RegisterHotKey` retornando 0 com erro 1409 → mensagem acima).
- [ ] **Step 2–4:** FAIL → implementar → PASS. **Step 5:** Commit `feat: Windows hotkeys, screen and clipboard`.

---

### Task 11: Interface e orquestração

**Files:**
- Create: `gtin_capture/ui/theme.py` (cores da 9.7: bg `#07101d`, panel `#0d1726`, panel2 `#101d2f`, border `#1f3047`, text `#f4f7fb`, muted `#8ea1b9`, accent `#2f6df6`, accent_hover `#245dd8`, success `#26c281`, warning `#f0a83c`, danger `#ef6472`), `ui/floating.py`, `ui/main_window.py`, `ui/overlay.py`, `ui/confirm_dialog.py`, `ui/controller.py`, `gtin_capture/main.py`, `gtin_capture/assets/` (ícone/logo extraídos da 9.7)
- Test: `tests/test_controller.py`

**Interfaces:**
- Consumes: `EngineWorker`, `History`, `Settings`, plataforma.
- Produces: `class Controller` — toda a lógica sem widgets, para testar com fakes:
  - `on_result(source: str, result: ScanResult) -> UiAction` onde `UiAction` é um de: `Copied(code)`, `NeedConfirm(read)`, `NeedChoice(reads)`, `NotFound(hint)`, `Status(text, state)`.
  - Regras: high → adiciona ao histórico, copia, `Status("GTIN copiado: <code>", "success")` (se duplicata: copia mesmo assim, status "<code> já estava na lista — copiado."); medium → `NeedConfirm`; ambiguous → `NeedChoice`; not_found → `NotFound("GTIN não identificado. Tente: clique direito na foto → Copiar imagem → F7")`; cancelled → "Leitura cancelada."; timeout → "Tempo limite de 13 segundos atingido. Leitura encerrada." (usa `timeout_s`).
  - `on_batch_result(path, result)` — high → lista; medium → lista com marca "⚠ conferir"; nada → acumula para o resumo "Importação concluída: N novo(s), M a conferir, K não lido(s)." Nunca copia em lote.
  - `on_clipboard_text(text)` — se captura ligada e `clean_clipboard_text` devolve código e texto ≠ último copiado pelo próprio app → adiciona com source "Ctrl+C".
- UI (Tk): janela flutuante conforme esboço do spec (botões "▥ LER DA TELA F8", "⧉ LER IMAGEM COPIADA F7", "Lista", linha de status, rodapé "F8 tela • Ctrl+F8 área • F9 parar"); janela principal com lista, contador, Copiar selecionados/Copiar todos/Remover/Limpar lista, Importar imagens, checkbox "Capturar GTIN ao copiar com Ctrl+C", duplo clique em item "⚠ conferir" abre confirmação; arrastar e soltar arquivos via `tkinterdnd2` **ou** `WM_DROPFILES`/`DragAcceptFiles` (escolha do implementador; source "Arrastar", segue as regras de leitura única); `ConfirmDialog` mostra `crop_png` ampliado, campo editável com o código (botão Confirmar só habilitado se `is_valid_gtin`), Descartar, e "Salvar para teste" (pede pasta na 1ª vez, grava imagem + linha em `labels.csv` da pasta); overlay de seleção multi-monitor usando o `dict` do monitor capturado; F8/Ctrl+F8 escondem as janelas do app via `withdraw` + `after(150)` antes de capturar (sem `sleep` na thread da UI); `after(100)` faz polling de `EngineWorker.poll()` e da fila de hotkeys; timeout via `after(timeout_s*1000)` → `worker.cancel("timeout")`; polling de texto da área de transferência a cada 500 ms. Modo diagnóstico: ao `not_found`, grava o recorte em `data_dir()/diagnostic/` e apaga arquivos > 7 dias na inicialização.
- [ ] **Step 1: Failing tests** (`test_controller.py`, sem Tk): `test_high_copies_and_adds`, `test_duplicate_still_copies`, `test_medium_needs_confirm`, `test_ambiguous_needs_choice`, `test_not_found_hint_text`, `test_batch_never_copies`, `test_clipboard_ignores_own_copy`, `test_timeout_message_uses_setting`.
- [ ] **Step 2–4:** FAIL → implementar Controller → PASS.
- [ ] **Step 5:** Implementar a UI e `main.py` (instância única via mutex nomeado `GTINCaptureProV10`; segunda instância só traz a janela à frente).
- [ ] **Step 6: Verificação manual** (roteiro): abrir uma imagem do conjunto sintético num visualizador → F8 → GTIN copiado; Ctrl+F8 recortando o código → lido; copiar uma imagem (`Copiar` no Explorer/navegador) → F7 → lido; F9 no meio de uma leitura → "Leitura cancelada." e CPU volta ao normal; importar 20 imagens → resumo; segundo monitor à esquerda, se houver.
- [ ] **Step 7:** Commit `feat: Tk UI and controller`.

---

### Task 12: Empacotamento

**Files:**
- Create: `build/gtin_capture.spec`, `build/installer.iss`, `build/build.ps1`, `README.md`

**Interfaces:**
- Consumes: `gtin_capture/main.py`, `gtin_capture/assets/`.
- Produces: `dist/GTINCapturePro/` (onedir) e `dist/GTINCapturePro-10.0-setup.exe`.

- [ ] **Step 1:** `.spec` onedir, `console=False`, ícone `oriontax.ico`, inclui modelos ONNX do rapidocr e `assets/`; `excludes`: `shapely`, `tqdm`, `rapidocr.inference_engine.openvino`, `rapidocr.inference_engine.paddle`, `rapidocr.inference_engine.pytorch`, `onnxruntime.datasets`, `onnxruntime.quantization`, `tkinter.test`.
- [ ] **Step 2:** `installer.iss`: instalação por usuário em `{localappdata}\Programs\GTINCapturePro`, atalho no menu Iniciar, opção "iniciar com o Windows", fecha a 9.7 se aberta (`AppMutex`/aviso), não remove `%APPDATA%\GTINCapturePro` na desinstalação.
- [ ] **Step 3:** `build.ps1`: venv limpo → `pip install -r requirements.txt pyinstaller` → `pytest -m "not slow"` → `pyinstaller` → `iscc`. Se houver certificado (`$env:SIGN_CERT`), `signtool sign` no exe e no setup.
- [ ] **Step 4: Verificar:** rodar `dist/GTINCapturePro/GTINCapturePro.exe` numa pasta sem Python; primeira leitura F8 em < 5 s; `Get-ChildItem dist -Recurse | Measure-Object Length -Sum` ≤ 150 MB; desconectar a rede e repetir uma leitura (deve funcionar).
- [ ] **Step 5:** README com instalação, atalhos, onde ficam os dados, como rodar benchmark e como montar conjunto real com "Salvar para teste".
- [ ] **Step 6:** Commit `build: onedir package and installer`.
