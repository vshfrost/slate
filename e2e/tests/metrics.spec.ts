import { expect, test } from "@playwright/test";

test("GET /metrics → 200, текст Prometheus із ресурсами сервера і версією", async ({ request }) => {
  const response = await request.get("/metrics");
  expect(response.status()).toBe(200);
  expect(response.headers()["content-type"]).toMatch(/^text\/plain/);
  const body = await response.text();
  expect(body).toMatch(/^slate_build_info\{version="[^"]+"\} 1(\.0)?$/m);
  expect(body).toMatch(/^slate_server_cpu_cores \d/m);
  expect(body).toMatch(/^slate_server_memory_total_bytes \d/m);
  expect(body).toMatch(/^slate_server_memory_available_bytes \d/m);
});

test("у контейнері без systemd нема метрик апок і показника збирача systemd, база є", async ({ request }) => {
  const body = await (await request.get("/metrics")).text();
  expect(body).not.toContain("slate_app_");
  expect(body).not.toContain('slate_collector_success{collector="systemd"}');
  expect(body).toMatch(/^slate_collector_success\{collector="database"\} 1(\.0)?$/m);
});
