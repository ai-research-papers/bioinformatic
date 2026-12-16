import json
from pathlib import Path

from md2bilingual.cli import main


def test_cli_dry_run_without_api_key_and_live_requires_key(tmp_path: Path, monkeypatch, capsys):
    md_file = tmp_path / "ch.md"
    md_file.write_text(
        "## Intro\n\nDNA replication begins at oriC.\n\n```\nCODE\n```\n", encoding="utf-8"
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("md2bilingual.cli.load_dotenv", lambda *a, **k: None)

    assert main([str(md_file), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "segments" in out.lower()

    assert main([str(md_file), "-o", str(tmp_path / "bilingual.json")]) != 0
    err = capsys.readouterr().err
    assert "GEMINI_API_KEY" in err


def test_cli_live_writes_atomic_json_and_cleans_checkpoint(tmp_path: Path, monkeypatch, capsys):
    md_file = tmp_path / "ch.md"
    md_file.write_text("## Intro\n\nDNA replication begins at oriC.\n", encoding="utf-8")
    out_file = tmp_path / "out" / "bilingual.json"
    secret = "test-secret-not-logged-98765"
    monkeypatch.setenv("GEMINI_API_KEY", secret)

    def fake_translate(segments, *, checkpoint_path, **kwargs):
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_text("{}", encoding="utf-8")
        return [
            {
                "id": 1,
                "en": segments[0].en,
                "vi": "Nhân đôi DNA bắt đầu tại oriC.",
                "key_terms": ["oriC"],
            }
        ]

    monkeypatch.setattr("md2bilingual.cli.translate_segments", fake_translate)
    assert main([str(md_file), "-o", str(out_file)]) == 0
    captured = capsys.readouterr()
    assert secret not in captured.out and secret not in captured.err
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(data) == 1 and data[0]["vi"].startswith("Nhân đôi")
    assert not (out_file.parent / f"{out_file.name}.checkpoint.json").exists()
