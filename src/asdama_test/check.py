"""Check the search's best cards with a Gemini decision model, through Pydantic AI.

The search ranks cards by how alike their seller pictures and the photo look, and one
similarity cannot tell a toy from its near-identical variants (another colour, foil
legs instead of plastic ones, another set of poses), nor a grey 3D print from the
glossy render of the same toy. A decision model looks at the buyer's photo beside two
pictures of each of the best cards and answers, for each card, the calibrated chance
that it is the buyer's product. It writes no text: each field of the agent's output
type is a question, and a `float` field from 0 to 1 is answered with the chance itself.
"""

import asyncio
import hashlib
import io
import json
import os
import string
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

# On its first agent run Pydantic AI prints a banner and checks online for a newer
# version; neither belongs in a server, so both are off unless set otherwise.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

import httpx2
from google.genai.types import HttpRetryOptions
from PIL import Image
from pydantic import BaseModel, Field, create_model
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.models import Model
from pydantic_ai.models.google_decisions import GoogleDecisionsModel
from pydantic_ai.providers.google import GoogleProvider

from asdama_test.dataset import Card, DataLayout
from asdama_test.images import load_image
from asdama_test.logging import get_logger
from asdama_test.search import (
    CHECKED_CARDS,
    CardChecker,
    CheckFailedError,
)
from asdama_test.settings import CheckSettings

log = get_logger(__name__)

INSTRUCTIONS: Final = (
    "A buyer photographed a toy from a shop that sells 3D-printed plastic toys, and a "
    "search engine picked candidate product cards for it. Seller pictures are glossy "
    "renders: a real print can differ in shade and gloss, can be printed in a single "
    "grey or another colour, and is sometimes painted by the buyer, so shape, parts, "
    "pose and pattern are the strongest evidence. Many cards are near-identical "
    "variants of one character: another colour, foil instead of plastic parts, other "
    "poses in a set, a mini size. Count a card as the buyer's product only when the "
    "visible details fit it. If the photo shows several toys, judge the main toy, the "
    "one the photo is mostly about. A toy in packaging, too far or too blurry to make "
    "out, or no toy at all, is no card's product."
)
# Two pictures per card: the second is often the only one that is not an infographic.
CARD_PICTURES: Final = 2
# Big enough for the model to see parts and colours, small enough to keep a request
# near 8,500 tokens.
_PHOTO_SIDE: Final = 1024
_PICTURE_SIDE: Final = 512
_LETTERS: Final = string.ascii_uppercase[:CHECKED_CARDS]


@dataclass(frozen=True)
class CardEvidence:
    """What the checker is shown of a card: its title, colour and pictures."""

    title: str
    color: str
    pictures: tuple[Path, ...]

    @classmethod
    def of(cls, card: Card, layout: DataLayout) -> CardEvidence:
        """Collect a card's evidence from the dataset."""
        pictures = tuple(layout.card_photos(card)[:CARD_PICTURES])
        return cls(card.title, card.color or "", pictures)


def verdict_type(count: int) -> type[BaseModel]:
    """Return the output type that asks, card by card, whether it is the product."""
    fields: dict[str, Any] = {
        f"card_{letter.lower()}": (
            float,
            Field(
                ge=0,
                le=1,
                description=f"Is the buyer's main toy exactly card {letter}'s product, "
                f"its visible details fitting card {letter}?",
            ),
        )
        for letter in _LETTERS[:count]
    }
    return create_model(
        f"CardVerdict{count}",
        __doc__="Which candidate cards are the product in the buyer's photo.",
        **fields,
    )


def prompt(
    photo: Image.Image, cards: Sequence[CardEvidence]
) -> list[str | BinaryContent]:
    """Lay out the photo and each card's pictures, saying which image is which.

    The model numbers the images in order, so the text names them by that number.
    """
    images = [BinaryContent(_jpeg(photo, _PHOTO_SIDE), media_type="image/jpeg")]
    lines = ["Image 1 is the buyer's photo. The candidate cards:"]
    for letter, card in zip(_LETTERS, cards, strict=False):
        first = len(images) + 1
        images.extend(
            BinaryContent(
                _jpeg(load_image(path), _PICTURE_SIDE), media_type="image/jpeg"
            )
            for path in card.pictures
        )
        shown = (
            f"images {first}-{len(images)}" if len(images) > first else f"image {first}"
        )
        colour = f", colour: {card.color}" if card.color else ""
        lines.append(
            f"Card {letter}: «{card.title}»{colour}; seller pictures: {shown}."
        )
    return ["\n".join(lines), *images]


class GeminiChecker:
    """Ask a decision model how likely each card is the product in a photo.

    One event loop on a thread of its own runs every request, so the HTTP client's
    connections stay on the loop that opened them, whichever thread asks.

    Args:
        model: A decision model, such as Gemini's, or a test stand-in.
        cards: The evidence of every card that can be asked about, by article.
        timeout: Seconds to wait for an answer.
    """

    def __init__(
        self, model: Model, cards: Mapping[int, CardEvidence], timeout: float
    ) -> None:
        self._cards = cards
        self._timeout = timeout
        self._agents = {
            count: Agent(
                model,
                output_type=verdict_type(count),
                instructions=INSTRUCTIONS,
                name="card_checker",
            )
            for count in range(1, len(_LETTERS) + 1)
        }
        questions = json.dumps(verdict_type(len(_LETTERS)).model_json_schema())
        digest = hashlib.sha256(f"{INSTRUCTIONS}{questions}".encode()).hexdigest()
        self._fingerprint = f"{model.system}:{model.model_name}:{digest[:12]}"
        self._loop = asyncio.new_event_loop()
        threading.Thread(
            target=self._loop.run_forever, name="card-checker", daemon=True
        ).start()

    @property
    def fingerprint(self) -> str:
        """Name the model and the questions, which together decide the answers."""
        return self._fingerprint

    def check(self, photo: Image.Image, nm_ids: Sequence[int]) -> tuple[float, ...]:
        """Return the chance that the photo's toy is each card's product.

        Raises:
            CheckFailedError: The model did not answer in time, or not at all.
        """
        evidence = [self._cards[nm_id] for nm_id in nm_ids]
        future = asyncio.run_coroutine_threadsafe(
            self._ask(photo, evidence), self._loop
        )
        try:
            return future.result(self._timeout)
        except TimeoutError as error:
            future.cancel()
            msg = f"no answer in {self._timeout:g} s"
            raise CheckFailedError(msg) from error
        except (AgentRunError, httpx2.HTTPError) as error:
            raise CheckFailedError(str(error)) from error

    async def _ask(
        self, photo: Image.Image, cards: Sequence[CardEvidence]
    ) -> tuple[float, ...]:
        result = await self._agents[len(cards)].run(prompt(photo, cards))
        output = result.output
        return tuple(
            float(getattr(output, f"card_{letter.lower()}"))
            for letter in _LETTERS[: len(cards)]
        )


class CachedChecker:
    """Remember a checker's answers in a file, so a rerun asks nothing twice.

    An answer is kept under the checker's fingerprint, the photo's pixels and the
    cards asked about, so a new model or new questions ask again.

    Args:
        checker: The checker to ask what is not remembered.
        path: The JSON Lines file of remembered answers.
    """

    def __init__(self, checker: CardChecker, path: Path) -> None:
        self._checker = checker
        self._path = path
        self._lock = threading.Lock()
        self._answers: dict[str, tuple[float, ...]] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._answers[row["key"]] = tuple(row["chances"])

    @property
    def fingerprint(self) -> str:
        """Name the model and the questions of the remembered checker."""
        return self._checker.fingerprint

    def check(self, photo: Image.Image, nm_ids: Sequence[int]) -> tuple[float, ...]:
        """Return the remembered answer, or ask the checker and remember it."""
        pixels = hashlib.sha256(photo.convert("RGB").tobytes()).hexdigest()
        key = f"{self.fingerprint}|{pixels}|{','.join(map(str, nm_ids))}"
        with self._lock:
            if key in self._answers:
                return self._answers[key]
        chances = self._checker.check(photo, nm_ids)
        with self._lock:
            self._answers[key] = chances
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps({"key": key, "chances": chances}) + "\n")
        return chances


def checker_from_settings(
    settings: CheckSettings,
    layout: DataLayout,
    cards: Iterable[Card],
    *,
    timeout: float | None = None,
) -> GeminiChecker | None:
    """Build the checker the settings name; None when it is off or has no key.

    Args:
        settings: The model, its key, the proxy and the time to wait.
        layout: Where the cards' pictures are.
        cards: The cards it can be asked about: the test base.
        timeout: Seconds to wait for an answer, retries included, in place of the
            settings' own: an evaluation waits out rate limits, a person does not.
    """
    if not settings.model:
        return None
    proxy = settings.proxy.get_secret_value() or None
    # Without a proxy of its own, the client follows HTTPS_PROXY like any other.
    client = httpx2.AsyncClient(proxy=proxy, timeout=settings.timeout)
    # Gemini answers busy spells with 429 and 503. The free tier allows 50,000 input
    # tokens a minute, about six checks, so backing off up to a minute rides it out.
    retries = HttpRetryOptions(attempts=8, initial_delay=2, max_delay=60)
    try:
        provider = GoogleProvider(
            api_key=settings.api_key.get_secret_value() or None,
            http_client=client,
            retry_options=retries,
        )
    except UserError:
        log.warning("card check off: no Gemini API key", hint="set GEMINI_API_KEY")
        return None
    evidence = {card.nm_id: CardEvidence.of(card, layout) for card in cards}
    model = GoogleDecisionsModel(settings.model, provider=provider)
    via = "setting" if proxy else "environment"
    log.info("card check on", model=settings.model, proxy=via)
    return GeminiChecker(model, evidence, timeout or settings.timeout)


def _jpeg(image: Image.Image, side: int) -> bytes:
    """Encode a copy of the image as a JPEG no longer than `side` on either edge."""
    small = image.convert("RGB")
    small.thumbnail((side, side))
    buffer = io.BytesIO()
    small.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()
