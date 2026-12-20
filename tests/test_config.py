import pytest

from chaosbank.config import llm_settings


@pytest.mark.parametrize("env,model,base", [
    ({"LLM_PROVIDER": "ollama"}, "ollama/mistral-nemo", "http://localhost:11434"),
    ({"LLM_PROVIDER": "ollama", "LLM_MODEL": "qwen2.5:7b", "OLLAMA_HOST": "http://ollama:11434"}, "ollama/qwen2.5:7b", "http://ollama:11434"),
    ({"LLM_PROVIDER": "ollama", "LLM_MODEL": "ollama_chat/llama3.1"}, "ollama_chat/llama3.1", "http://localhost:11434"),
    ({"LLM_PROVIDER": "huggingface", "LLM_MODEL": "Qwen/Qwen2.5-7B-Instruct"}, "openai/Qwen/Qwen2.5-7B-Instruct", "https://router.huggingface.co/v1"),
    ({"LLM_PROVIDER": "openai"}, "gpt-4o", None),
    ({"LLM_PROVIDER": "openai_compatible", "LLM_MODEL": "m", "LLM_BASE_URL": "http://vllm:8000/v1"}, "openai/m", "http://vllm:8000/v1"),
])
def test_provider_mapping(monkeypatch, env, model, base):
    for key in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "OLLAMA_HOST"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    cfg = llm_settings()
    assert cfg.model == model and cfg.api_base == base


def test_unknown_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(ValueError):
        llm_settings()
