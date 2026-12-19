"""What the API serves, loaded once when it starts."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from asdama_test.catalog.service import Catalog
from asdama_test.check import CachedChecker, checker_from_settings
from asdama_test.clarity import load_probe
from asdama_test.dataset import Card, DataLayout, read_jsonl
from asdama_test.evaluate import blank_queries, fair
from asdama_test.index import CatalogIndex
from asdama_test.labels import read_labels
from asdama_test.matcher import Thresholds
from asdama_test.photo_search.service import PhotoFinder
from asdama_test.search import Searcher
from asdama_test.settings import Settings
from asdama_test.split import Split, read_same_products
from asdama_test.testset.service import HeldOutPhotos

if TYPE_CHECKING:
    from asdama_test.vision import PhotoEncoder


@dataclass(frozen=True)
class AppContext:
    """The services the routes call, sharing one dataset and one set of models."""

    catalog: Catalog
    finder: PhotoFinder
    testset: HeldOutPhotos


def load_context(settings: Settings, encoder: PhotoEncoder) -> AppContext:
    """Load the test base, its index and the evaluation results.

    Args:
        settings: Where the data is, which thresholds decide and who checks.
        encoder: The models that embed a photo, the same that built the index.
    """
    layout = DataLayout(settings.data.dir)
    split = Split.load(layout.split).merged(read_same_products(layout.same_products))
    # Unlisted variants too: a held-out photo with no toy can be of one of them.
    listed = read_jsonl(layout.cards, Card)
    if layout.unlisted_cards.exists():
        listed += read_jsonl(layout.unlisted_cards, Card)
    cards = {card.nm_id: card for card in listed}
    catalog = Catalog(layout, cards, split.base)
    probe = load_probe(settings.model.clarity, encoder.embedder.model_name)
    base_cards = [cards[nm_id] for nm_id in split.base]
    gemini = checker_from_settings(settings.check, layout, base_cards)
    # The answers the evaluation saved: a photo it checked gets the same answer here,
    # even when Gemini is rate-limited or down.
    checker = None if gemini is None else CachedChecker(gemini, layout.gemini_checks)
    checked = Thresholds(settings.check.accept, settings.check.margin)
    finder = PhotoFinder(
        Searcher(
            encoder,
            CatalogIndex.load(layout.index_dir, base=split.base),
            probe,
            checker,
        ),
        Thresholds(settings.match.accept, settings.match.margin, checked),
        catalog,
    )
    labels = read_labels(layout.labels)
    held_out = [*fair(split.part("test"), labels), *blank_queries(labels)]
    testset = HeldOutPhotos.load(layout, held_out, catalog, finder, labels)
    return AppContext(catalog, finder, testset)
