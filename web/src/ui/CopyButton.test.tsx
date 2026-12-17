import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { CopyButton } from "./CopyButton";

test("copies the text and says so", async () => {
  const user = userEvent.setup();
  render(<CopyButton text="578485649" label="Скопировать артикул" />);

  await user.click(screen.getByRole("button", { name: "Скопировать артикул" }));

  expect(await navigator.clipboard.readText()).toBe("578485649");
  expect(screen.getByRole("status").textContent).toBe("Скопировано");
});
