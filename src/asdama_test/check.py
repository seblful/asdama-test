"""Check the search's best cards with a Gemini decision model, through Pydantic AI.

The search ranks cards by how alike their seller pictures and the photo look, and one
similarity cannot tell a toy from its near-identical variants (another colour, foil
legs instead of plastic ones, another set of poses), nor a grey 3D print from the
glossy render of the same toy. A decision model looks at the buyer's photo beside four
pictures of each of the best cards and picks the one card that is the buyer's product,
or none. It writes no text: the agent's output type is one pick-one question, answered
with a probability for each option, so the cards compete with each other the way
near-identical variants have to be told apart.

On a photo of several toys the detector's boxes are drawn on the photo, numbered, and
the question becomes whether any of those toys is a card's product: the buyer's own
toy need not be the one the photo is mostly about.
"""

import ast
import asyncio
import hashlib
import inspect
import io
import json
import os
import string
import textwrap
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

# On its first agent run Pydantic AI prints a banner and checks online for a newer
# version; neither belongs in a server, so both are off unless set otherwise.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")

import httpx2
from google.genai.types import HttpRetryOptions
from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field, create_model
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.models import Model
from pydantic_ai.models.google_decisions import GoogleDecisionsModel
from pydantic_ai.providers.google import GoogleProvider

from asdama_test.dataset import Card, DataLayout
from asdama_test.images import Box, load_image
from asdama_test.logging import get_logger
from asdama_test.search import (
    CHECKED_CARDS,
    CardChecker,
    CheckFailedError,
)
from asdama_test.settings import CheckSettings

log = get_logger(__name__)

INSTRUCTIONS: Final = (
    "A buyer photographed a toy from a shop that sells 3D-printed plastic toys, and "
    "a search engine picked the candidate product cards that look most like it. "
    "They are often near-identical variants of one character: another colour, foil "
    "instead of plastic parts, other poses in a set, a mini size. Compare the "
    "candidates with each other and with the photo, and pick the one card whose "
    "product the toy is. Seller pictures are glossy renders, so a real print can look "
    "less shiny and its detail softer, but it keeps the colours of the variant that "
    "was bought: when candidates differ in colour, the toy's colour decides between "
    "them. Shape, parts, pose and pattern must fit as well. Pick none when no card "
    "fits, and when the toy is in packaging, too far or too blurry to make out, or "
    "there is no toy at all."
)
# Said on a photo of one toy, or when the detector saw no more than one.
ONE_TOY: Final = (
    "If the photo shows several toys, judge the one the photo is mostly about."
)
# Said when the detector saw several toys; their boxes are drawn on the photo.
SEVERAL_TOYS: Final = (
    "The photo shows several toys, outlined in numbered boxes. The buyer's toy may be "
    "any of them, not only the biggest: pick the card whose product is one of the "
    "outlined toys."
)
NONE: Final = "none"
# Four pictures per card: the first two are mostly infographics, the rest show the toy
# from other sides.
CARD_PICTURES: Final = 4
# Big enough for the model to see parts and colours, small enough to keep a request
# within the free tier's tokens a minute.
_PHOTO_SIDE: Final = 1024
_PICTURE_SIDE: Final = 512
# The photo keeps the full detail; at medium resolution a card picture costs about half
# the tokens, which keeps four pictures a card near the 8,500 tokens of two.
_CARD_RESOLUTION: Final = {"media_resolution": {"level": "MEDIA_RESOLUTION_MEDIUM"}}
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


def pick_type(count: int, *, several: bool = False) -> type[BaseModel]:
    """Return the output type that asks which of `count` cards is the product, if any.

    Args:
        count: How many cards are offered, lettered from A.
        several: The photo shows several outlined toys, any of which may be the one.
    """
    options = (*_LETTERS[:count], NONE)
    toy = "one of the outlined toys" if several else "the buyer's toy"
    return create_model(
        f"CardPick{count}{'Several' if several else ''}",
        __doc__="Which candidate card is the product in the buyer's photo.",
        product=(
            Literal[options],  # ty: ignore[invalid-type-form]
            Field(
                description=f"Which card's product is {toy} exactly, its visible "
                f"details fitting that card: the card's letter, or {NONE}."
            ),
        ),
    )


def outlined(photo: Image.Image, boxes: Sequence[Box]) -> Image.Image:
    """Return a copy of the photo with each toy's box drawn on it and numbered."""
    marked = photo.convert("RGB")
    draw = ImageDraw.Draw(marked)
    width = max(3, round(max(marked.size) / 200))
    font = ImageFont.load_default(size=max(16, round(max(marked.size) / 25)))
    for number, (x0, y0, x1, y1) in enumerate(boxes, 1):
        draw.rectangle((x0, y0, x1, y1), outline=(255, 0, 255), width=width)
        label = str(number)
        left, top, right, bottom = draw.textbbox((x0, y0), label, font=font)
        draw.rectangle((left - 4, top - 4, right + 4, bottom + 4), fill=(255, 0, 255))
        draw.text((x0, y0), label, fill=(255, 255, 255), font=font)
    return marked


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
                _jpeg(load_image(path), _PICTURE_SIDE),
                media_type="image/jpeg",
                vendor_metadata=_CARD_RESOLUTION,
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
            (count, several): Agent(
                model,
                output_type=pick_type(count, several=several),
                instructions=f"{INSTRUCTIONS} {SEVERAL_TOYS if several else ONE_TOY}",
                name="card_checker",
            )
            for count in range(1, len(_LETTERS) + 1)
            for several in (False, True)
        }
        questions = json.dumps(
            [
                pick_type(len(_LETTERS), several=s).model_json_schema()
                for s in (False, True)
            ]
        )
        said = (
            f"{INSTRUCTIONS}{ONE_TOY}{SEVERAL_TOYS}"
            f"{CARD_PICTURES}{_PHOTO_SIDE}{_PICTURE_SIDE}{_CARD_RESOLUTION}"
        )
        shown = _code_digest(prompt, outlined, _jpeg)
        digest = hashlib.sha256(
            f"{said}{questions}{shown}{_evidence_digest(cards)}".encode()
        ).hexdigest()
        self._fingerprint = f"{model.system}:{model.model_name}:{digest[:12]}"
        self._loop = asyncio.new_event_loop()
        threading.Thread(
            target=self._loop.run_forever, name="card-checker", daemon=True
        ).start()

    @property
    def fingerprint(self) -> str:
        """Name the model, the questions and the cards' evidence, which decide answers.

        The code that lays out the request counts too, so a new prompt layout, image
        size or card title asks again rather than replaying an answer to another.
        """
        return self._fingerprint

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return the chance that the photo's toy is each card's product.

        Args:
            photo: The buyer's photo.
            nm_ids: The cards to choose from, best first.
            boxes: The toys the detector saw; two or more are drawn on the photo.

        Raises:
            CheckFailedError: The model did not answer in time, or not at all.
        """
        evidence = [self._cards[nm_id] for nm_id in nm_ids]
        several = len(boxes) >= 2
        shown = outlined(photo, boxes) if several else photo
        future = asyncio.run_coroutine_threadsafe(
            self._ask(shown, evidence, several=several), self._loop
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
        self, photo: Image.Image, cards: Sequence[CardEvidence], *, several: bool
    ) -> tuple[float, ...]:
        agent = self._agents[len(cards), several]
        result = await agent.run(prompt(photo, cards))
        letters = _LETTERS[: len(cards)]
        details = result.response.provider_details or {}
        chances = details.get("probabilities", {}).get("product")
        if not isinstance(chances, dict):
            # A model that only names its pick, as test models do, is sure of it.
            picked = getattr(result.output, "product", NONE)
            return tuple(1.0 if letter == picked else 0.0 for letter in letters)
        return tuple(float(chances.get(letter, 0.0)) for letter in letters)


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

    def check(
        self, photo: Image.Image, nm_ids: Sequence[int], boxes: Sequence[Box] = ()
    ) -> tuple[float, ...]:
        """Return the remembered answer, or ask the checker and remember it."""
        pixels = hashlib.sha256(photo.convert("RGB").tobytes()).hexdigest()
        key = f"{self.fingerprint}|{pixels}|{','.join(map(str, nm_ids))}"
        if len(boxes) >= 2:
            key += "|" + ";".join(",".join(map(str, box)) for box in boxes)
        with self._lock:
            if key in self._answers:
                return self._answers[key]
        chances = self._checker.check(photo, nm_ids, boxes)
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


def _code_digest(*functions: Callable[..., object]) -> str:
    """Return a digest of what the functions do, blind to layout, comments and docs.

    A reworded docstring or a reformatted line must not throw away answers that took
    hours of a rate-limited model to collect; a changed statement must.
    """
    parts = []
    for function in functions:
        node = ast.parse(textwrap.dedent(inspect.getsource(function))).body[0]
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and ast.get_docstring(node) is not None
        ):
            node.body = node.body[1:]
        parts.append(ast.dump(node))
    return hashlib.sha256("".join(parts).encode()).hexdigest()


def _evidence_digest(cards: Mapping[int, CardEvidence]) -> str:
    """Return a digest of every card's title, colour and pictures, in article order.

    A picture is named by its card folder and file, not its full path, so the same
    data copied to another machine keeps its remembered answers.
    """
    rows = [
        [
            nm_id,
            card.title,
            card.color,
            [path.relative_to(path.parent.parent).as_posix() for path in card.pictures],
        ]
        for nm_id, card in sorted(cards.items())
    ]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()


def _jpeg(image: Image.Image, side: int) -> bytes:
    """Encode a copy of the image as a JPEG no longer than `side` on either edge."""
    small = image.convert("RGB")
    small.thumbnail((side, side))
    buffer = io.BytesIO()
    small.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()
