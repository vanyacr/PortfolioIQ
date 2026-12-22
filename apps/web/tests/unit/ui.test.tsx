import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button, Empty, Modal } from "@/components/ui";
import { money, queryString } from "@/lib/data";

afterEach(cleanup);

describe("workspace UI", () => {
  it("labels unavailable financial values", () => {
    expect(money(null)).toBe("Unavailable");
    expect(money("123456.78")).toContain("1,23,456.78");
  });
  it("encodes filter values and preserves pagination offset zero", () => {
    expect(queryString({ owner: "A & B", sector: "", offset: 0 })).toBe("?owner=A+%26+B&offset=0");
  });
  it("renders empty state action", () => {
    const open = vi.fn();
    render(<Empty title="No holdings" action={<Button onClick={open}>Import CSV</Button>}>Upload a trade.</Empty>);
    fireEvent.click(screen.getByRole("button", { name: "Import CSV" }));
    expect(open).toHaveBeenCalledOnce();
    expect(screen.getByRole("heading", { name: "No holdings" })).toBeDefined();
  });
  it("provides a named, keyboard-dismissible dialog", () => {
    const close = vi.fn();
    render(<Modal open onOpenChange={close} title="Edit position" description="Change the account details."><button>Save</button></Modal>);
    expect(screen.getByRole("dialog", { name: "Edit position" })).toBeDefined();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(close).toHaveBeenCalledWith(false);
  });
});
