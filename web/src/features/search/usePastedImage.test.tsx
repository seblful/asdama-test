import { fireEvent, render } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { usePastedImage } from "./usePastedImage";

/** Mount the hook with a callback to watch. */
function Listener({ onImage }: { onImage: (file: File) => void }) {
  usePastedImage(onImage);
  return null;
}

test("a pasted image is handed over, other pasted things are not", () => {
  const onImage = vi.fn();
  render(<Listener onImage={onImage} />);
  const photo = new File(["x"], "toy.png", { type: "image/png" });
  const text = new File(["x"], "notes.txt", { type: "text/plain" });

  fireEvent.paste(window, { clipboardData: { files: [text] } });
  fireEvent.paste(window, { clipboardData: { files: [text, photo] } });

  expect(onImage).toHaveBeenCalledOnce();
  expect(onImage).toHaveBeenCalledWith(photo);
});
