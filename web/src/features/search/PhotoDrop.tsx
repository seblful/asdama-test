import { type ReactNode, useRef, useState } from "react";
import { IconImagePlus } from "../../ui/icons";
import { FrameLabel, PhotoFrame } from "../../ui/PhotoFrame";

/** Return the first image among dropped or chosen files. */
function firstImage(files: FileList | null): File | undefined {
  return Array.from(files ?? []).find((file) => file.type.startsWith("image/"));
}

/**
 * Where a photo comes in: dropped, chosen or pasted. Empty, its frame is one big
 * target; around a photo, it still takes a drop and offers to choose another.
 * Its three rows (label, frame, caption) line up with the card's beside it.
 */
export function PhotoDrop({
  onFile,
  label,
  caption,
  children,
  className = "",
}: {
  onFile: (file: File) => void;
  label: string;
  caption?: ReactNode;
  children?: ReactNode;
  className?: string;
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
      className={`relative flex flex-col gap-3 ${className}`}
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
      <FrameLabel className="lg:self-end">{label}</FrameLabel>
      {children ? (
        <PhotoFrame>{children}</PhotoFrame>
      ) : (
        <button
          type="button"
          onClick={() => input.current?.click()}
          className="group block w-full rounded-3xl bg-white/60 transition hover:bg-white"
        >
          <PhotoFrame dashed>
            <span className="flex flex-col items-center gap-5 p-6 text-center">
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
                  — вставить из буфера
                </span>
              </span>
            </span>
          </PhotoFrame>
        </button>
      )}
      <div className="space-y-2">
        {children ? (
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 space-y-0.5 text-sm text-zinc-500">
              {caption}
            </div>
            <button
              type="button"
              onClick={() => input.current?.click()}
              className="inline-flex shrink-0 items-center gap-2 rounded-full bg-white px-4 py-2 text-sm font-medium ring-1 ring-zinc-200 transition hover:bg-zinc-50"
            >
              <IconImagePlus className="size-4" />
              Другое фото
            </button>
          </div>
        ) : (
          <p className="text-sm text-zinc-500">
            Лучше всего — игрушка целиком и без упаковки.
          </p>
        )}
        {rejected ? (
          <p role="alert" className="text-sm text-critical">
            Это не фото: выберите изображение — JPG, PNG или WEBP.
          </p>
        ) : null}
      </div>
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
      {dragging ? (
        <div className="pointer-events-none absolute inset-0 grid place-items-center rounded-3xl border-2 border-dashed border-zinc-900 bg-white/85 text-lg font-medium backdrop-blur-sm">
          Отпустите, чтобы найти
        </div>
      ) : null}
    </section>
  );
}
