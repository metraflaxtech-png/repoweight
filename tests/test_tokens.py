import pytest

from repoweight.tokens import estimate_tokens, get_counter


def test_empty_text_is_zero():
    assert estimate_tokens("") == 0


@pytest.mark.parametrize("text", ["hello", " world", "def", "x"])
def test_short_words_are_one_token(text):
    assert estimate_tokens(text) == 1


def test_long_words_cost_more_than_short_words():
    assert estimate_tokens("internationalization") > estimate_tokens("intern")


def test_digits_are_grouped_in_threes():
    assert estimate_tokens("123") == 1
    assert estimate_tokens("1234567") == 3


def test_whitespace_runs_are_cheap():
    assert estimate_tokens(" " * 8) == 1
    assert estimate_tokens("\n" * 3) == 1


def test_grows_roughly_linearly_with_repetition():
    one = estimate_tokens("def add(a, b):\n    return a + b\n")
    ten = estimate_tokens("def add(a, b):\n    return a + b\n" * 10)
    assert 9 * one <= ten <= 11 * one


def test_cjk_text_costs_about_a_token_per_character():
    text = "日本語のテキストです"
    assert len(text) * 0.5 <= estimate_tokens(text) <= len(text) * 1.2


def test_accented_words_are_counted():
    assert estimate_tokens("café naïve résumé") >= 3


def test_python_snippet_in_expected_range():
    code = (
        "import os\n\n"
        "def read_config(path: str) -> dict:\n"
        "    if not os.path.exists(path):\n"
        "        raise FileNotFoundError(path)\n"
        "    with open(path) as fh:\n"
        "        return json.load(fh)\n"
    )
    # tiktoken o200k_base: 44 tokens
    assert 36 <= estimate_tokens(code) <= 54


def test_prose_in_expected_range():
    # tiktoken o200k_base: 18 tokens
    text = "The quick brown fox jumps over the lazy dog, then naps in the warm afternoon sun."
    assert 16 <= estimate_tokens(text) <= 24


def test_default_counter_label():
    counter, label = get_counter(False)
    assert counter is estimate_tokens
    assert "estimated" in label


def test_exact_counter_needs_tiktoken():
    try:
        import tiktoken  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError):
            get_counter(True)
    else:
        counter, label = get_counter(True)
        assert counter("hello world") == 2
        assert "exact" in label


@pytest.mark.parametrize("name", ["cl100k", "o200k"])
def test_explicit_encoding(name, monkeypatch):
    from repoweight import tokens

    calls = []

    def load(encoding):
        calls.append(encoding)
        return len

    monkeypatch.setattr(tokens, "tiktoken_counter", load)
    count, label = get_counter(tokenizer=name)
    assert count("test") == 4
    assert calls == [name + "_base"]
    assert label == "exact, tiktoken " + name + "_base"


@pytest.mark.parametrize("name", ["hf:", "", "unknown"])
def test_invalid_tokenizer(name):
    with pytest.raises(ValueError):
        get_counter(tokenizer=name)


def test_hf_extra_is_optional(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "tokenizers", None)
    with pytest.raises(ImportError, match=r"repoweight\[hf\]"):
        get_counter(tokenizer="hf:org/model")
    assert get_counter()[0] is estimate_tokens


def test_offline_hf_file_directory_and_cache(tmp_path, monkeypatch):
    tokenizers = pytest.importorskip("tokenizers")
    hub = pytest.importorskip("huggingface_hub")
    path = tmp_path / "tokenizer.json"
    tokenizer = tokenizers.Tokenizer(tokenizers.models.WordLevel({"a": 0, "?": 1}, unk_token="?"))
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    if hasattr(tokenizer, "compile"):
        tokenizer.padding = tokenizers.Padding(length=4)
        tokenizer.truncation = tokenizers.Truncation(max_length=2)
    else:
        tokenizer.enable_padding(length=4)
        tokenizer.enable_truncation(max_length=2)
    tokenizer.save(str(path))
    monkeypatch.setattr(
        hub,
        "try_to_load_from_cache",
        lambda model, file: str(path) if (model, file) == ("org/model", "tokenizer.json") else None,
    )
    for source in (str(path), str(tmp_path), "org/model"):
        count, label = get_counter(tokenizer="hf:" + source)
        assert label.startswith("exact, hf:")
        assert count("a a a") == 3
        assert count("") == 0
    with pytest.raises(ValueError, match="offline"):
        get_counter(tokenizer="hf:org/missing")
    path.write_text("invalid", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot load"):
        get_counter(tokenizer=f"hf:{path}")
