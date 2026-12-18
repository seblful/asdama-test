// Export the ASDAMA catalog listing from a logged-out browser tab.
//
// Wildberries' catalog API sits behind an antibot challenge, so the listing is read
// from the page itself. Open
// https://www.wildberries.ru/catalog/zdorove/ozdorovlenie/tags/asdama, paste this
// into the DevTools console and wait: it scrolls until no new cards load, then
// downloads listing.json. Save it as data/wildberries/export.json and run
// `uv run asdama-test collect`.
//
// Past the brand's own cards the tag page fills up with unrelated products, so only
// cards whose caption names ASDAMA are kept.
(async () => {
  const seen = new Map();
  const grab = () =>
    document.querySelectorAll("article[data-nm-id]").forEach((card) => {
      const nmId = Number(card.dataset.nmId);
      const img = card.querySelector("img")?.src;
      if (!seen.has(nmId) && img) seen.set(nmId, { card, img });
    });
  let stale = 0;
  while (stale < 40) {
    const before = seen.size;
    window.scrollBy(0, 600);
    await new Promise((resolve) => setTimeout(resolve, 700));
    grab();
    stale = seen.size === before ? stale + 1 : 0;
  }
  const listing = [...seen.entries()]
    .filter(([, { card }]) => /ASDAMA/i.test(card.innerText))
    .map(([nmId, { img }]) => ({ nm_id: nmId, image_base: img.split("/images/")[0] }));
  const blob = new Blob([JSON.stringify(listing, null, 1)], { type: "application/json" });
  const link = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(blob),
    download: "listing.json",
  });
  link.click();
  console.log(`exported ${listing.length} cards`);
})();
