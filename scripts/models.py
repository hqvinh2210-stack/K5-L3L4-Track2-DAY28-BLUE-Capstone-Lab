from huggingface_hub import snapshot_download

if __name__ == "__main__":
    snapshot_download(
        repo_id="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        revision="aa6fa97c49c48024dd71e35cb23e622b2eaeb159",
        local_dir="models/embed",
        ignore_patterns=["onnx/*", "openvino/*", "*.h5", "*.msgpack", "pytorch_model.bin"],
    )
