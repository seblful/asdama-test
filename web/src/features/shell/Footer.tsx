/** The line under every page: what this is and what it is built on. */
export function Footer() {
  return (
    <footer className="border-t border-zinc-200/80">
      <div className="mx-auto flex max-w-6xl flex-col gap-1 px-5 py-6 text-sm text-zinc-500 sm:flex-row sm:justify-between sm:px-8">
        <p>Прототип к тестовому заданию: поиск игрушки ASDAMA по фото.</p>
        <p>Данные Wildberries · YOLOE-26 + SigLIP 2 + Gemini</p>
      </div>
    </footer>
  );
}
