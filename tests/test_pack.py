import os
import subprocess
import xml.etree.ElementTree as ET

from repoweight.pack import git_churn, pack, score
from repoweight.scan import scan
from repoweight.tokens import estimate_tokens

from .conftest import write


def test_pack_respects_budget(sample):
    repo = scan(sample, use_git=False)
    for budget in (300, 1_000, 5_000):
        packed = pack(repo, budget)
        assert estimate_tokens(packed.text) <= budget
        assert packed.tokens <= budget


def test_pack_prefers_readme_and_source_and_skips_noise(sample):
    repo = scan(sample, use_git=False)
    packed = pack(repo, 5_000)
    paths = {f.path for f in packed.files}
    assert "README.md" in paths
    assert "src/app/main.py" in paths
    assert not any(f.category == "noise" for f in packed.files)
    assert "package-lock.json" not in packed.text


def test_tests_excluded_unless_asked(sample):
    repo = scan(sample, use_git=False)
    assert "tests/test_main.py" not in {f.path for f in pack(repo, 20_000).files}
    assert "tests/test_main.py" in {f.path for f in pack(repo, 20_000, include_tests=True).files}


def test_markdown_lists_files_and_fences(sample):
    repo = scan(sample, use_git=False)
    text = pack(repo, 5_000).text
    assert text.startswith("# sample: packed context")
    assert "## src/app/main.py" in text
    assert "```py" in text


def test_fence_is_longer_than_backticks_inside(sample):
    write(sample, "docs/guide.md", "# Guide\n\n```bash\nmake test\n```\n" * 3)
    repo = scan(sample, use_git=False)
    text = pack(repo, 20_000).text
    assert "````md" in text


def test_xml_format_is_well_formed(sample):
    write(sample, "src/app/tricky.py", "s = ']]>'\n")
    repo = scan(sample, use_git=False)
    packed = pack(repo, 20_000, fmt="xml")
    root = ET.fromstring(packed.text)
    assert root.tag == "repository"
    tricky = [f for f in root if f.get("path") == "src/app/tricky.py"]
    assert tricky and "]]>" in tricky[0].text


def test_xml_escapes_special_chars_in_repo_and_file_names(tmp_path):
    root = tmp_path / "repo & tools"
    body = "s = 'a & b <c> \"d\" ]]>'\n"
    write(root, "main & helper.py", body)
    repo = scan(root, use_git=False)
    packed = pack(repo, 20_000, fmt="xml")
    parsed = ET.fromstring(packed.text)
    assert parsed.get("name") == "repo & tools"
    files = list(parsed)
    assert [f.get("path") for f in files] == ["main & helper.py"]
    assert files[0].text == body


def test_zero_budget_packs_nothing(sample):
    repo = scan(sample, use_git=False)
    assert pack(repo, 0).files == []


def test_score_prefers_root_readme_over_nested_readme(sample):
    repo = scan(sample, use_git=False)
    files = {f.path: f for f in repo.files}
    write(sample, "docs/README.md", "nested")
    nested = {f.path: f for f in scan(sample, use_git=False).files}["docs/README.md"]
    assert score(files["README.md"], {}, {}) > score(nested, {}, {})


def test_git_churn_preserves_exact_unicode_and_space_filenames(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", "init", "-q", str(root)], check=True, env=env)
    subprocess.run(["git", "-C", str(root), "config", "core.quotepath", "true"], check=True, env=env)

    unicode_name = "café.py"
    spaced_name = "notes with space.py"
    (root / unicode_name).write_text("first\n", encoding="utf-8")
    (root / spaced_name).write_text("first\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, env=env)
    subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "first"], check=True, env=env)
    (root / unicode_name).write_text("second\n", encoding="utf-8")
    (root / spaced_name).write_text("second\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, env=env)
    subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "second"], check=True, env=env)

    churn = git_churn(root)

    assert churn == {unicode_name: 2, spaced_name: 2}
