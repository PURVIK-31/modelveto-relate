"""Illustrative application (synthetic wiring) used by the ModelVeto demo.

ModelVeto never imports or runs this file: `python -m app.cli audit-repo examples/local-assistant` reads it with a
static AST scan and reconciles the model reference with ./modelveto.yaml. The application itself is invented; the
model it names is a real, pinned Hugging Face revision.
"""

from huggingface_hub import hf_hub_download
from llama_cpp import Llama

CHAT_REPO = "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF"
CHAT_REVISION = "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba"
CHAT_FILE = "onellm-doey-v1-llama-3.2-1b-it-q8_0.gguf"


def load_chat_model() -> Llama:
    path = hf_hub_download(repo_id=CHAT_REPO, filename=CHAT_FILE, revision=CHAT_REVISION)
    return Llama(model_path=path, n_ctx=2048)


def answer(question: str) -> str:
    out = load_chat_model().create_chat_completion(messages=[{"role": "user", "content": question}])
    return out["choices"][0]["message"]["content"]
