"""Where a run executed: the host machine and the device of each component.

Recorded in every run summary so times and memory can be read against the
hardware they were measured on (ADR 0062). The PyTorch rule mirrors
``vipi.local_decisions.LocalDecisionModel._runtime``. Local OCR runs on CPU
through ONNX Runtime, and Wolf Defender runs on CPU.
"""

import os
from pathlib import Path
import platform
import subprocess

from vipi.config import LOCAL_DECISION_PROVIDERS, ScanOptions, cache_directory
from vipi.detection.providers.jev import Jev
from vipi.detection.providers.openai import Decisions
from vipi.local_decisions import d1_mlx_identity

TORCH_MODELS = (*LOCAL_DECISION_PROVIDERS, "wolf-defender")
# Hosted decision providers: the model ID each sends and the API it calls.
CLOUD_DECISION_MODELS = {
    "openai": (Decisions.model, "OpenAI Decisions API"),
    "jev": (Jev.model, "TypeSafe API"),
}
# The API each hosted OCR provider calls (vipi.ocr.cloud).
CLOUD_OCR_SERVICES = {
    "google": "Google Cloud Vision DOCUMENT_TEXT_DETECTION",
    "openai": "OpenAI Responses API",
    "mistral": "Mistral OCR API",
}


def sysctl(key):
    try:
        result = subprocess.run(
            ["sysctl", "-n", key], check=False, capture_output=True, text=True
        )
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def cpu_name():
    if platform.system() == "Darwin":
        return sysctl("machdep.cpu.brand_string")
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


def torch_device():
    """The device and dtype local decision models select on this host."""
    import torch

    if torch.cuda.is_available():
        properties = torch.cuda.get_device_properties(0)
        return {
            "device": "cuda",
            "dtype": "bfloat16",
            "name": properties.name,
            "memory_bytes": properties.total_memory,
        }
    if torch.backends.mps.is_available():
        return {"device": "mps", "dtype": "float16", "name": "Apple GPU (MPS)"}
    return {"device": "cpu", "dtype": "float32"}


def machine():
    import psutil

    return {
        "system": platform.platform(),
        "cpu": cpu_name(),
        "physical_cpus": psutil.cpu_count(logical=False),
        "logical_cpus": os.cpu_count(),
        "memory_bytes": psutil.virtual_memory().total,
    }


def record(scan_options, *, device=None, host=None):
    """Host and per-component devices for one configuration's scan options."""
    options = ScanOptions(**scan_options)
    local_models = {
        options.resolved_decision_provider,
        options.resolved_detector,
    } & set(LOCAL_DECISION_PROVIDERS)
    mlx = (
        d1_mlx_identity(cache_directory() / "decisions/d1")
        if "d1" in local_models
        else None
    )
    if mlx:
        local_models.remove("d1")
    # Looked up at call time so tests can replace the module functions.
    selected = (device or torch_device)() if local_models else None

    def component(name):
        if name == "d1" and mlx:
            return {"model": mlx["model"], "device": "metal", "dtype": "int8"}
        if name in LOCAL_DECISION_PROVIDERS:
            return {
                "model": name,
                "device": selected["device"],
                "dtype": selected["dtype"],
            }
        if name == "wolf-defender":
            return {"model": name, "device": "cpu", "dtype": "float32"}
        model, service = CLOUD_DECISION_MODELS[name]
        return {"model": model, "provider": name, "service": service, "device": "api"}

    local_ocr = options.resolved_ocr_execution_mode == "local"
    gpu = {"name": "Apple GPU (MLX Metal)"} if mlx else None
    if selected and selected["device"] != "cpu":
        gpu = {
            key: selected[key] for key in ("name", "memory_bytes") if key in selected
        }
    return {
        "host": {**(host or machine)(), "gpu": gpu},
        "ocr": {"model": options.resolved_ocr_model, "device": "cpu"}
        if local_ocr
        else {
            "model": options.resolved_ocr_model,
            "provider": options.resolved_ocr_provider,
            "service": CLOUD_OCR_SERVICES[options.resolved_ocr_provider],
            "device": "api",
        },
        "decision": component(options.resolved_decision_provider),
        "detector": component(options.resolved_detector),
    }


def describe_component(value):
    if value["device"] == "api":
        return f"{value['model']} via {value.get('service', 'API')}"
    precision = f", {value['dtype']}" if value.get("dtype") else ""
    return f"{value['model']} on {value['device'].upper()}{precision}"


def report_lines(execution):
    """Markdown lines for the run report."""
    host = execution["host"]
    memory = (
        f"{host['memory_bytes'] / 1024**3:.0f} GiB RAM"
        if host.get("memory_bytes")
        else "RAM unknown"
    )
    gpu = host.get("gpu")
    gpu_text = gpu["name"] if gpu else "no GPU used"
    if gpu and gpu.get("memory_bytes"):
        gpu_text += f" ({gpu['memory_bytes'] / 1024**3:.0f} GiB)"
    return [
        "",
        "## Execution",
        "",
        f"Host: {host.get('cpu') or 'CPU unknown'}; "
        f"{host.get('physical_cpus') or '?'} physical / "
        f"{host.get('logical_cpus') or '?'} logical CPUs; {memory}; {gpu_text}; "
        f"{host.get('system') or 'system unknown'}.",
        "",
        f"OCR: {describe_component(execution['ocr'])}. "
        f"OCR review: {describe_component(execution['decision'])}. "
        f"Injection detector: {describe_component(execution['detector'])}.",
    ]
