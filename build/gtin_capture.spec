# PyInstaller spec — GTIN Capture Pro v10 (onedir)
# Uso: pyinstaller build/gtin_capture.spec --distpath dist --workpath build/out --noconfirm
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).parent

datas = [(str(ROOT / "gtin_capture" / "assets"), "gtin_capture/assets")]
datas += collect_data_files("rapidocr", includes=["**/*.yaml", "models/*.onnx"])

excludes = [
    "matplotlib", "scipy", "pandas", "IPython", "pytest",
    "rapidocr.inference_engine.openvino", "rapidocr.inference_engine.paddle",
    "rapidocr.inference_engine.pytorch", "rapidocr.inference_engine.mnn",
    "onnxruntime.datasets", "onnxruntime.quantization", "onnxruntime.transformers",
    "onnxruntime.tools", "tkinter.test", "win32com", "pythoncom", "pywintypes",
]

a = Analysis(
    [str(ROOT / "gtin_capture" / "main.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["gtin_capture.engine.worker", "gtin_capture.engine.pipeline"],
    excludes=excludes,
    noarchive=False,
)
# Não usados: vídeo do OpenCV (ffmpeg, ~40 MB) e AVIF do Pillow
DROP = ("opencv_videoio_ffmpeg", "_avif")
a.binaries = [b for b in a.binaries if not any(d in b[0] for d in DROP)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="GTINCapturePro",
    icon=str(ROOT / "gtin_capture" / "assets" / "oriontax.ico"),
    console=False,
    upx=False,
    version=None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="GTINCapturePro", upx=False)
