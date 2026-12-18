import json

from conftest import ROOT

from clausewright.generate import BUYER, FIELDS, TRAPS, generate


def test_same_seed_same_bytes(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(a, seed=7)
    generate(b, seed=7)
    for f in sorted(a.iterdir()):
        assert f.read_bytes() == (b / f.name).read_bytes()


def test_committed_corpus_matches_generator(tmp_path):
    generate(tmp_path, seed=7)
    committed = ROOT / "corpus"
    for f in sorted(tmp_path.iterdir()):
        assert f.read_text() == (committed / f.name).read_text(), f.name


def test_every_trap_appears_once_in_the_first_ten(corpus):
    labels = [json.loads(p.read_text()) for p in sorted(corpus.glob("*.label.json"))]
    assert sorted(lbl["trap"] for lbl in labels) == sorted(TRAPS[:10])
    for lbl in labels:
        assert list(lbl["fields"]) == FIELDS


def test_committed_corpus_has_25_agreements_and_every_trap():
    labels = [json.loads(p.read_text()) for p in sorted((ROOT / "corpus").glob("*.label.json"))]
    assert len(labels) == 25
    assert {lbl["trap"] for lbl in labels} == set(TRAPS)


def test_buyer_is_always_fernhill(corpus):
    for doc in corpus.glob("*.txt"):
        assert f"{BUYER}, a Delaware corporation" in doc.read_text()
