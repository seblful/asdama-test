import { createFileRoute } from "@tanstack/react-router";
import { CatalogBrowser } from "../features/catalog/CatalogBrowser";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/base")({ component: BasePage });

/** The cards the search can find. */
function BasePage() {
  return (
    <>
      <PageHeader title="База товаров">
        Карточки ASDAMA с Wildberries, среди которых программа ищет игрушку:
        фото, точное название, артикул и ссылка — как в карточке. Фото из
        отзывов в базу не входят.
      </PageHeader>
      <CatalogBrowser />
    </>
  );
}
