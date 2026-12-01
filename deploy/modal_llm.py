"""Open-weight cost-floor model for the eval: Qwen3-8B on vLLM, served on Modal.

It exposes an OpenAI-compatible endpoint with tool calling, protected by an API key that you
keep in a Modal Secret. The eval reaches it with `--backend openai`.

One-time setup (from your own machine, with the Modal CLI logged in):

    pip install modal==1.6.4
    modal secret create claims-desk-llm VLLM_API_KEY=<a long random string>
    modal deploy deploy/modal_llm.py

`modal deploy` prints the URL, like https://<workspace>--claims-desk-llm-serve.modal.run.
Then point the eval at it:

    python -m evals.run --backend openai --model qwen3-8b \
        --base-url https://<workspace>--claims-desk-llm-serve.modal.run/v1

Cost: one L40S at Modal's list price (about $1.95 an hour as of late 2026; check modal.com/pricing),
billed only while a container is up. It scales to zero after 10 idle minutes. The first request
after that waits for a cold start (model load, a few minutes the first time, faster once the
weights are cached in the volume).

Status: written against Modal 1.6.4 and vLLM 0.34.0 but not yet deployed. The vLLM flags used
here (`--enable-auto-tool-choice`, `--tool-call-parser hermes`, `--reasoning-parser qwen3`) are the
ones Qwen documents for vLLM tool calling.
"""

from __future__ import annotations

import subprocess

import modal

MODEL = "Qwen/Qwen3-8B"
REVISION = "b968826d9c46dd6066d109eabc6255188de91218"  # pinned for reproducible runs
SERVED_NAME = "qwen3-8b"
VLLM_VERSION = "0.34.0"
PORT = 8000
MINUTES = 60

image = (
    modal.Image.debian_slim(python_version="3.12")
    .uv_pip_install(f"vllm=={VLLM_VERSION}", "huggingface_hub[hf_transfer]")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)
hf_cache = modal.Volume.from_name("claims-desk-hf-cache", create_if_missing=True)
vllm_cache = modal.Volume.from_name("claims-desk-vllm-cache", create_if_missing=True)

app = modal.App("claims-desk-llm")


@app.function(
    image=image,
    gpu="L40S",
    secrets=[modal.Secret.from_name("claims-desk-llm", required_keys=["VLLM_API_KEY"])],
    volumes={"/root/.cache/huggingface": hf_cache, "/root/.cache/vllm": vllm_cache},
    scaledown_window=10 * MINUTES,
    timeout=60 * MINUTES,
    max_containers=1,
)
@modal.concurrent(max_inputs=32)
@modal.web_server(port=PORT, startup_timeout=15 * MINUTES)
def serve() -> None:
    cmd = [
        "vllm", "serve", MODEL,
        "--revision", REVISION,
        "--served-model-name", SERVED_NAME,
        "--host", "0.0.0.0",
        "--port", str(PORT),
        "--api-key", "$VLLM_API_KEY",
        "--max-model-len", "32768",
        "--enable-auto-tool-choice",
        "--tool-call-parser", "hermes",
        "--reasoning-parser", "qwen3",
        "--uvicorn-log-level", "info",
    ]
    # Through a shell so $VLLM_API_KEY expands from the secret without appearing in Modal's logs.
    subprocess.Popen(" ".join(cmd), shell=True)


@app.local_entrypoint()
def smoke() -> None:
    """`modal run deploy/modal_llm.py` prints the endpoint URL and checks /v1/models answers."""
    import json
    import os
    import urllib.request

    url = serve.get_web_url()
    print("endpoint:", url)
    key = os.environ.get("VLLM_API_KEY")
    if not key:
        print("set VLLM_API_KEY locally to also check the endpoint")
        return
    req = urllib.request.Request(f"{url}/v1/models", headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=20 * MINUTES) as r:
        print(json.dumps(json.load(r), indent=2))
