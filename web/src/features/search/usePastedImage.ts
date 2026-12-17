import { useEffect, useRef } from "react";

/** Call `onImage` with an image pasted anywhere on the page, as with Ctrl+V. */
export function usePastedImage(onImage: (file: File) => void): void {
  // The listener is added once and reads the latest callback through a ref, so a
  // new callback on every render does not re-subscribe.
  const latest = useRef(onImage);
  useEffect(() => {
    latest.current = onImage;
  });

  useEffect(() => {
    function handlePaste(event: ClipboardEvent) {
      const files = Array.from(event.clipboardData?.files ?? []);
      const image = files.find((file) => file.type.startsWith("image/"));
      if (image) {
        event.preventDefault();
        latest.current(image);
      }
    }
    window.addEventListener("paste", handlePaste);
    return () => window.removeEventListener("paste", handlePaste);
  }, []);
}
