// Export ASDAMA's toys on Ozon with their buyers' review photos, for a training set.
//
// Ozon is a separate marketplace, so its buyer photos never meet the Wildberries test.
// Pages are read through the JSON endpoint the site's own pages load, one request at
// a time. Open https://ozon.by/seller/asdama/, paste this into the DevTools console
// and wait about half an hour. It downloads ozon_export.json; save it as
// data/ozon/export.json and run `uv run asdama-test collect-ozon`.
//
// As with a Wildberries product group, the variants of an Ozon model share one review
// list, and every review names the variant the buyer received (`itemId`). Reviewer
// names are not exported.
(async () => {
  const DELAY_MS = 600;
  const state = (window.ozonExport = {
    phase: "listing",
    requests: 0,
    products: {},
    reviews: {},
    failed: [],
  });
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const page = async (url) => {
    for (let attempt = 1; attempt <= 3; attempt++) {
      await sleep(DELAY_MS * attempt ** 2);
      state.requests++;
      try {
        const response = await fetch(
          `/api/entrypoint-api.bx/page/json/v2?url=${encodeURIComponent(url)}`,
          { credentials: "include" },
        );
        if (response.ok) return await response.json();
      } catch {
        // A dropped connection is retried like an error status.
      }
    }
    state.failed.push(url);
    return null;
  };
  const widgets = (json, name) =>
    Object.entries(json?.widgetStates ?? {})
      .filter(([key]) => key.startsWith(`${name}-`))
      .map(([, value]) => JSON.parse(value));

  // The seller's catalog, page by page, as its infinite scroll would load it.
  const listed = new Set();
  for (let url = location.pathname; url; ) {
    const before = listed.size;
    const json = await page(url);
    for (const grid of widgets(json, "tileGridDesktop")) {
      for (const item of grid.items ?? []) listed.add(String(item.sku));
    }
    // The first page links on from its paginator widget, the later ones at the top.
    const next = widgets(json, "infiniteVirtualPaginator")[0]?.nextPage ?? json?.nextPage;
    url = listed.size > before ? next : null;
  }

  const product = async (sku) => {
    const json = await page(`/product/${sku}/`);
    if (!json) return;
    const crumbs = widgets(json, "breadCrumbs")[0]?.breadcrumbs ?? [];
    state.products[sku] = {
      sku: Number(sku),
      title: widgets(json, "webProductHeading")[0]?.title ?? "",
      category: crumbs.map((crumb) => crumb.text),
      images: (widgets(json, "webGallery")[0]?.images ?? []).map((image) => image.src),
      listed: listed.has(sku),
    };
  };
  state.phase = "products";
  for (const sku of listed) await product(sku);

  // The shop also sells clothes; only toys are worth their reviews. A model is read
  // once: a review list whose first page is all known came through another variant.
  state.phase = "reviews";
  const toys = Object.values(state.products).filter((p) =>
    p.category.includes("Игрушки и игры"),
  );
  for (const toy of toys) {
    for (let url = `/product/${toy.sku}/reviews/`, first = true; url; first = false) {
      const json = await page(url);
      const reviews = widgets(json, "webListReviews")[0]?.reviews ?? [];
      const fresh = reviews.filter((review) => !state.reviews[review.uuid]);
      if (!fresh.length && (first || reviews.length)) break;
      for (const review of fresh) {
        const content = review.content ?? {};
        state.reviews[review.uuid] = {
          uuid: review.uuid,
          sku: Number(review.itemId),
          score: content.score ?? 0,
          published_at: review.publishedAt,
          comment: content.comment ?? "",
          positive: content.positive ?? "",
          negative: content.negative ?? "",
          photos: (content.photos ?? []).map((photo) => photo.url),
        };
      }
      url = json?.nextPage;
    }
  }

  // Variants that were reviewed but are no longer in the catalog.
  state.phase = "reviewed variants";
  const reviewed = new Set(Object.values(state.reviews).map((r) => String(r.sku)));
  for (const sku of reviewed) if (!state.products[sku]) await product(sku);

  state.result = {
    seller: location.pathname,
    exported_at: new Date().toISOString(),
    products: Object.values(state.products),
    reviews: Object.values(state.reviews),
    failed: state.failed,
  };
  state.phase = "done";
  console.log(
    `exported ${state.result.products.length} products, ${state.result.reviews.length} reviews`,
  );
  if (window.ozonExportKeepInPage) return;
  const blob = new Blob([JSON.stringify(state.result)], { type: "application/json" });
  const link = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(blob),
    download: "ozon_export.json",
  });
  link.click();
})();
