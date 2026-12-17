import { createFileRoute } from "@tanstack/react-router";
import { CatalogBrowser } from "../features/catalog/CatalogBrowser";
import { PageHeader } from "../ui/PageHeader";

export const Route = createFileRoute("/base")({ component: BasePage });

/** The cards the search can find. */
function BasePage() {
  return (
    <>
      <PageHeader title="Тестовая база">
        Карточки ASDAMA, выбранные из каталога Wildberries. Фото, точное
        название, артикул и ссылка взяты из карточки; фото из отзывов в базу не
        входят.
      </PageHeader>
      <CatalogBrowser />
    </>
  );
}
