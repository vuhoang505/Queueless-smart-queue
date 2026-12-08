import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/public/branches?*", async (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ items: [{ id: "branch-1", organization_id: "organization-1", name: "Trung tâm Quận 1", slug: "quan-1", address: "01 Nguyễn Huệ, Quận 1", timezone: "Asia/Ho_Chi_Minh", phone: null, is_open: true, business_hours: [{ weekday: (new Date().getDay() + 6) % 7, open_time: "08:00:00", close_time: "17:00:00", is_closed: false }] }], total: 1, page: 1, page_size: 1 }) }));
});

test("khách hàng tìm thấy chi nhánh trên desktop và mobile", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /Lấy số trước/i })).toBeVisible();
  await expect(page.getByText("Trung tâm Quận 1")).toBeVisible();
  await expect(page.getByRole("link", { name: /Chọn dịch vụ/i })).toHaveAttribute("href", "/chi-nhanh/branch-1");
});

test("hiển thị trạng thái ngoại tuyến có thể tiếp cận", async ({ page, context }) => {
  await page.goto("/");
  await context.setOffline(true);
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await expect(page.getByRole("status")).toContainText("đang ngoại tuyến");
});
