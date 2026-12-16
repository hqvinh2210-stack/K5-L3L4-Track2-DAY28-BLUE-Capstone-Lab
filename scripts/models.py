import os
import shutil
from pathlib import Path

from huggingface_hub import snapshot_download

from scripts.init_env import ROOT, read_env

TEI_WEIGHTS = "onnx/model_quint8_avx2.onnx"


def download() -> None:
    target = ROOT / "models" / "embed"
    config = read_env(ROOT / ".env") | os.environ
    tei = config.get("DAY28_EMBEDDING_BACKEND") == "tei"
    common = ["*.json", "1_Pooling/*.json", "*.model"]
    snapshot_download(
        repo_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        revision="aa6fa97c49c48024dd71e35cb23e622b2eaeb159",
        local_dir=target,
        allow_patterns=[*common, TEI_WEIGHTS if tei else "model.safetensors"],
    )
    if tei:
        served = target / "onnx" / "model.onnx"
        if not served.is_file():
            try:
                os.link(target / TEI_WEIGHTS, served)
            except OSError:
                temporary = Path(str(served) + ".part")
                shutil.copyfile(target / TEI_WEIGHTS, temporary)
                temporary.replace(served)


if __name__ == "__main__":
    download()
