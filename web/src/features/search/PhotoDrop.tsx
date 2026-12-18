import { type ReactNode, useRef, useState } from "react";
import { IconImagePlus } from "../../ui/icons";

/** Return the first image among dropped or chosen files. */
function firstImage(files: FileList | null): File | undefined {
  return Array.from(files ?? []).find((file) => file.type.startsWith("image/"));
}

/**
 * Where a photo comes in: dropped, chosen or pasted. Empty, it is one big target;
 * around a photo, it still takes a drop and offers to choose another.
 */
export function PhotoDrop({
  onFile,
  caption,
  children,
}: {
  onFile: (file: File) => void;
  caption?: string;
  children?: ReactNode;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [rejected, setRejected] = useState(false);

  function take(files: FileList | null) {
    const image = firstImage(files);
    // A file that is not a photo is told off, not silently ignored.
    setRejected(image === undefined && (files?.length ?? 0) > 0);
    if (image) {
      onFile(image);
    }
  }

  return (
    <section
      aria-label="Фото для поиска"
      className="relative"
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        const into = event.relatedTarget;
        if (!(into instanceof Node && event.currentTarget.contains(into))) {
          setDragging(false);
        }
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        take(event.dataTransfer.files);
      }}
    >
      {children ? (
        <>
          {children}
          <div className="mt-4 flex items-center justify-between gap-3">
            <p className="min-w-0 truncate text-sm text-zinc-500">{caption}</p>
            <button
              type="button"
              onClick={() => input.current?.click()}
              className="inline-flex shrink-0 items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-medium ring-1 ring-zinc-200 transition hover:bg-zinc-100"
            >
              <IconImagePlus className="size-4" />
              Другое фото
            </button>
          </div>
        </>
      ) : (
        <button
          type="button"
          onClick={() => input.current?.click()}
          className="group flex aspect-[4/3] w-full flex-col items-center justify-center gap-5 rounded-3xl border-2 border-dashed border-zinc-300 bg-white p-8 text-center transition hover:border-zinc-400"
        >
          <span className="grid size-14 place-items-center rounded-2xl bg-zinc-900 text-white shadow-lg shadow-zinc-900/20 transition group-hover:scale-105">
            <IconImagePlus className="size-6" />
          </span>
          <span className="space-y-1.5">
            <span className="block text-lg font-medium">
              Перетащите фото игрушки
            </span>
            <span className="block text-sm text-zinc-500">
              или нажмите, чтобы выбрать файл
            </span>
            <span className="block pt-2 text-sm text-zinc-500">
              <kbd className="rounded-md bg-zinc-100 px-1.5 py-0.5 font-sans text-xs text-zinc-600 ring-1 ring-zinc-200">
                Ctrl+V
              </kbd>{" "}
              — вставить из буфера обмена
            </span>
          </span>
        </button>
      )}
      <input
        ref={input}
        type="file"
        accept="image/*"
        aria-label="Выбрать фото"
        tabIndex={-1}
        className="sr-only"
        onChange={(event) => {
          take(event.target.files);
          // Cleared so that choosing the same file again still searches.
          event.target.value = "";
        }}
      />
      {rejected ? (
        <p role="alert" className="mt-3 text-sm text-critical">
          Это не фото: выберите изображение — JPG, PNG или WEBP.
        </p>
      ) : null}
      {dragging ? (
        <div className="pointer-events-none absolute inset-0 grid place-items-center rounded-3xl border-2 border-dashed border-zinc-900 bg-white/85 text-lg font-medium backdrop-blur-sm">
          Отпустите, чтобы найти
        </div>
      ) : null}
    </section>
  );
}
