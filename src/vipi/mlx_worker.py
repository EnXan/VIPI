"""Run one offline MLX model in the interpreter prepared by `vipi setup`."""

import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys


def respond(message, output):
    print(json.dumps(message, allow_nan=False), file=output, flush=True)


def load_model(directory):
    import mlx.core as mx
    from mlx_vlm import load, predict
    from PIL import Image

    if not mx.metal.is_available():
        raise RuntimeError("The 8-bit d1 model requires Apple Metal.")
    if not directory.is_dir():
        raise ValueError("Prepared 8-bit d1 weights are missing. Rerun vipi setup.")
    mx.set_default_device(mx.gpu)
    model, processor = load(
        str(directory), local_files_only=True, trust_remote_code=False
    )

    def ask(request):
        images = [
            Image.frombytes("RGB", size, base64.b64decode(data))
            for size, data in request["images"]
        ]
        questions = request["questions"]
        try:
            result = predict(
                model, processor, request["state"], questions, images=images or None
            )
        finally:
            mx.synchronize()
            mx.clear_cache()
        answers = {}
        for name, question in questions.items():
            answer = result["answers"][name]
            if question["type"] == "noul":
                answers[name] = {"type": "noul", "noul": answer["probability"]}
            elif question["type"] == "choice":
                answers[name] = {
                    "type": "choice",
                    "choice": answer["value"],
                    "confidence": answer["metadata"]["confidence"],
                    "probabilities": answer["probabilities"],
                }
            else:
                raise ValueError(f"Unsupported d1 question type: {question['type']}")
        return {"answers": answers, "usage": result["usage"]}

    return ask


def main(directory):
    output = sys.stdout
    with redirect_stdout(sys.stderr):
        try:
            ask = load_model(directory)
        except Exception as error:
            respond({"error": str(error)}, output)
            return
        respond({"ready": True}, output)
        for line in sys.stdin:
            try:
                respond({"response": ask(json.loads(line))}, output)
            except Exception as error:
                respond({"error": str(error)}, output)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
