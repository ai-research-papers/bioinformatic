import json
from pathlib import Path

from md2bilingual.segmenter import Segment
from md2bilingual.translator import load_glossary, translate_segments


def test_translate_skips_passthrough_and_rejoins_verbatim_en(tmp_path: Path):
    segs = [
        Segment(1, "Genome replication starts at oriC.", False),
        Segment(2, "```\nCOUNT(Text, Pattern)\n```", True),
        Segment(3, "DnaA binds to the DnaA box.", False),
    ]
    called_ids = []

    def fake_runner(batch, model, glossary):
        called_ids.append([s.id for s in batch])
        return [{"id": s.id, "vi": f"VI:{s.id}", "key_terms": ["oriC"]} for s in batch]

    out = translate_segments(
        segs,
        checkpoint_path=tmp_path / "out.checkpoint.json",
        batch_size=10,
        batch_runner=fake_runner,
    )
    assert called_ids == [[1, 3]]
    assert [x["id"] for x in out] == [1, 2, 3]
    assert out[0]["en"] == segs[0].en and out[0]["vi"] == "VI:1"
    assert out[1]["en"] == segs[1].en and out[1]["vi"] == segs[1].en and out[1]["key_terms"] == []


def test_translate_resumes_from_checkpoint(tmp_path: Path):
    segs = [Segment(i, f"Sentence {i}.", False) for i in range(1, 5)]
    cp = tmp_path / "bilingual.json.checkpoint.json"
    cp.write_text(
        json.dumps({"1": {"vi": "Câu 1.", "key_terms": []}, "2": {"vi": "Câu 2.", "key_terms": []}}),
        encoding="utf-8",
    )
    called = []

    def fake_runner(batch, model, glossary):
        called.extend(s.id for s in batch)
        return [{"id": s.id, "vi": f"Câu {s.id}.", "key_terms": []} for s in batch]

    out = translate_segments(
        segs, checkpoint_path=cp, batch_size=2, resume=True, batch_runner=fake_runner
    )
    assert called == [3, 4]
    assert [x["vi"] for x in out] == ["Câu 1.", "Câu 2.", "Câu 3.", "Câu 4."]


def test_translate_splits_batch_on_missing_id(tmp_path: Path):
    segs = [Segment(i, f"Sentence {i}.", False) for i in range(1, 5)]
    batch_sizes_seen = []

    def flaky_runner(batch, model, glossary):
        batch_sizes_seen.append(len(batch))
        if len(batch) > 2:
            # Drop last item to trigger validation failure -> recursive halving
            return [{"id": s.id, "vi": f"VI {s.id}", "key_terms": []} for s in batch[:-1]]
        return [{"id": s.id, "vi": f"VI {s.id}", "key_terms": []} for s in batch]

    out = translate_segments(
        segs,
        checkpoint_path=tmp_path / "cp.json",
        batch_size=4,
        concurrency=1,
        batch_runner=flaky_runner,
    )
    assert 4 in batch_sizes_seen and 2 in batch_sizes_seen
    assert [x["id"] for x in out] == [1, 2, 3, 4]


def test_translate_recovers_from_corrupt_checkpoint(tmp_path: Path):
    segs = [Segment(1, "Hello DNA.", False)]
    cp = tmp_path / "corrupt.checkpoint.json"
    cp.write_text("{not valid json", encoding="utf-8")

    out = translate_segments(
        segs,
        checkpoint_path=cp,
        resume=True,
        batch_runner=lambda b, m, g: [{"id": 1, "vi": "Xin chào DNA.", "key_terms": ["DNA"]}],
    )
    assert out[0]["vi"] == "Xin chào DNA."


def test_load_glossary_merges_custom_terms(tmp_path: Path):
    gpath = tmp_path / "glossary.json"
    gpath.write_text(json.dumps({"de Bruijn graph": "đồ thị de Bruijn"}), encoding="utf-8")
    g = load_glossary(gpath)
    assert g["de Bruijn graph"] == "đồ thị de Bruijn"
    assert "oriC" in g


def test_translate_no_resume_ignores_existing_checkpoint(tmp_path: Path):
    segs = [Segment(1, "First.", False), Segment(2, "Second.", False)]
    cp = tmp_path / "cp.json"
    cp.write_text(json.dumps({"1": {"vi": "Cũ 1.", "key_terms": []}}), encoding="utf-8")
    called = []

    def fake_runner(batch, model, glossary):
        called.extend(s.id for s in batch)
        return [{"id": s.id, "vi": f"Mới {s.id}.", "key_terms": []} for s in batch]

    out = translate_segments(
        segs, checkpoint_path=cp, batch_size=2, resume=False, batch_runner=fake_runner
    )
    assert called == [1, 2]
    assert [x["vi"] for x in out] == ["Mới 1.", "Mới 2."]


def test_translate_validation_handles_extra_duplicate_empty_and_corrupt_warning(
    tmp_path: Path, capsys
):
    segs = [Segment(1, "One.", False), Segment(2, "Two.", False)]
    cp = tmp_path / "bad.checkpoint.json"
    cp.write_text("{broken", encoding="utf-8")
    attempts = []

    def weird_runner(batch, model, glossary):
        attempts.append(len(batch))
        if len(batch) == 2:
            # Return duplicate ID + unexpected ID on first try, empty vi on second try
            if len(attempts) == 1:
                return [
                    {"id": 1, "vi": "Một.", "key_terms": []},
                    {"id": 999, "vi": "Thừa.", "key_terms": []},
                ]
            return [
                {"id": 1, "vi": "   ", "key_terms": []},
                {"id": 2, "vi": "Hai.", "key_terms": []},
            ]
        return [{"id": s.id, "vi": f"VI {s.id}", "key_terms": []} for s in batch]

    out = translate_segments(
        segs, checkpoint_path=cp, batch_size=2, concurrency=1, resume=True, batch_runner=weird_runner
    )
    assert "corrupt checkpoint" in capsys.readouterr().err.lower()
    assert [x["vi"] for x in out] == ["VI 1", "VI 2"]
    assert 1 in attempts


def test_translate_cancels_queued_batches_on_fatal_error(tmp_path: Path):
    import pytest

    segs = [Segment(i, f"Seg {i}.", False) for i in range(1, 11)]
    ran_batches = []

    def failing_runner(batch, model, glossary):
        ran_batches.append([s.id for s in batch])
        raise RuntimeError("Invalid API key")

    with pytest.raises(RuntimeError, match="Invalid API key"):
        translate_segments(
            segs,
            checkpoint_path=tmp_path / "cp.json",
            batch_size=2,
            concurrency=1,
            batch_runner=failing_runner,
        )
    # Must stop after the first failing batch instead of burning all 5 queued batches
    assert len(ran_batches) == 1


def test_is_transient_error_classification():
    from md2bilingual.translator import BatchValidationError, _is_transient_error

    assert _is_transient_error(TimeoutError()) is True
    assert _is_transient_error(ConnectionError()) is True
    assert _is_transient_error(BatchValidationError("Text mentions 500 nucleotides and timeout")) is False

