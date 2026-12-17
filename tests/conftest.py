from pathlib import Path

import pytest

from clausewright.generate import generate
from clausewright.pipeline import Meter, Supervisor, load_manifests, load_rates

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def corpus(tmp_path):
    out = tmp_path / "corpus"
    generate(out, seed=7, count=10)
    return out


@pytest.fixture
def meter():
    return Meter(load_rates(ROOT / "config" / "rates.json"))


@pytest.fixture
def supervisor(meter):
    return Supervisor(load_manifests(), meter)
