import { expect, test } from "@playwright/test";

import { CORRELATION_HEADER } from "../support/stack";

test("GET /healthz → 200 і {status: ok}", async ({ request }) => {
  const response = await request.get("/healthz");
  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({ status: "ok" });
});

test("відповідь отримує згенерований correlation ID", async ({ request }) => {
  const response = await request.get("/healthz");
  expect(response.headers()[CORRELATION_HEADER]).toMatch(/^[0-9a-f]{32}$/);
});

test("безпечний correlation ID із запиту зберігається", async ({ request }) => {
  const response = await request.get("/healthz", {
    headers: { [CORRELATION_HEADER]: "req-42.a_b" },
  });
  expect(response.headers()[CORRELATION_HEADER]).toBe("req-42.a_b");
});

for (const unsafe of ["a".repeat(65), "with space", "bad/slash", "x;drop"]) {
  test(`небезпечний correlation ID "${unsafe.slice(0, 12)}" замінюється`, async ({ request }) => {
    const response = await request.get("/healthz", {
      headers: { [CORRELATION_HEADER]: unsafe },
    });
    expect(response.headers()[CORRELATION_HEADER]).toMatch(/^[0-9a-f]{32}$/);
  });
}
