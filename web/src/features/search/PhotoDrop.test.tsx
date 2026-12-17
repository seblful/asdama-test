import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { PhotoDrop } from "./PhotoDrop";

const PHOTO = new File(["x"], "toy.png", { type: "image/png" });

test("a chosen photo is handed over", async () => {
  const onFile = vi.fn();
  render(<PhotoDrop onFile={onFile} />);

  await userEvent.upload(screen.getByLabelText("Выбрать фото"), PHOTO);

  expect(onFile).toHaveBeenCalledWith(PHOTO);
});

test("a dropped photo is handed over, a dropped text file is not", () => {
  const onFile = vi.fn();
  render(<PhotoDrop onFile={onFile} />);
  const target = screen.getByRole("region", { name: "Фото для поиска" });
  const text = new File(["x"], "notes.txt", { type: "text/plain" });

  fireEvent.dragOver(target);
  expect(screen.getByText("Отпустите, чтобы найти")).toBeDefined();
  fireEvent.drop(target, { dataTransfer: { files: [text] } });
  fireEvent.drop(target, { dataTransfer: { files: [PHOTO] } });

  expect(onFile).toHaveBeenCalledOnce();
  expect(screen.queryByText("Отпустите, чтобы найти")).toBeNull();
});

test("around a photo it offers to choose another", () => {
  render(
    <PhotoDrop onFile={vi.fn()} caption="toy.png">
      <img alt="фото" src="blob:x" />
    </PhotoDrop>,
  );

  expect(screen.getByRole("button", { name: "Другое фото" })).toBeDefined();
  expect(screen.getByText("toy.png")).toBeDefined();
});
