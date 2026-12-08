import { beforeEach, describe, expect, it } from "vitest";
import { useTicketStore } from "./tickets";

describe("ticket store", () => {
  beforeEach(() => { localStorage.clear(); useTicketStore.setState({ tickets: [] }); });
  it("chỉ giữ phiên bản mới nhất của cùng một vé", () => {
    const base = { ticketId: "ticket-1", accessToken: "secret", displayNumber: "A001", branchName: "Trung tâm", savedAt: "2026-01-01T00:00:00Z" };
    useTicketStore.getState().save(base);
    useTicketStore.getState().save({ ...base, displayNumber: "A002" });
    expect(useTicketStore.getState().tickets).toHaveLength(1);
    expect(useTicketStore.getState().tokenFor("ticket-1")).toBe("secret");
  });
});
