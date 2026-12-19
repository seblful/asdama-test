import { createFileRoute } from "@tanstack/react-router";
import { PhotoSearch } from "../features/search/PhotoSearch";
import { PageHeader } from "../ui/PageHeader";

interface SearchParams {
  photo?: string;
}

export const Route = createFileRoute("/")({
  validateSearch: (search: Record<string, unknown>): SearchParams =>
    typeof search.photo === "string" ? { photo: search.photo } : {},
  component: SearchPage,
});

/** The home page: search for a toy by its photo. */
function SearchPage() {
  const { photo } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <div className="mx-auto max-w-[53rem] space-y-10">
      <PageHeader title="Поиск игрушки по фото">
        Загрузите фото игрушки — программа найдёт её карточку на Wildberries:
        точное название, артикул и ссылку. Если игрушек на фото несколько, ищет
        каждую.
      </PageHeader>
      <PhotoSearch
        photoId={photo}
        onPhotoChange={(id) =>
          navigate({
            search: id === undefined ? {} : { photo: id },
            resetScroll: false,
          })
        }
      />
    </div>
  );
}
