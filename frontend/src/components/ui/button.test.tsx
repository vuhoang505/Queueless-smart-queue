import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./button";

describe("Button", () => {
  it("gọi handler khi người dùng kích hoạt", async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Lấy số</Button>);
    await userEvent.click(screen.getByRole("button", { name: "Lấy số" }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it("khóa thao tác và báo trạng thái khi đang xử lý", () => {
    render(<Button loading>Đang cấp số</Button>);
    expect(screen.getByRole("button", { name: "Đang cấp số" })).toBeDisabled();
  });
});
