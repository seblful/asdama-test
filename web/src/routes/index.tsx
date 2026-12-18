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
    <>
      <PageHeader title="Поиск игрушки по фото">
        Загрузите фото игрушки — программа найдёт её среди карточек ASDAMA
        тестовой базы и покажет карточку Wildberries: точное название, артикул,
        ссылку и фото. Если игрушек на фото несколько, найдёт каждую.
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
    </>
  );
}
