import { expect, test } from "@playwright/test";

import { API_URL, FAKE_PROWLARR_URL, PROWLARR_LOGIN_PASSWORD, PROWLARR_PROXY_URL } from "../support/stack";

type WebRequest = { method: string; path: string; cookie: string; authorization: string | null; body: string };
const webRequests = async (): Promise<WebRequest[]> =>
  ((await (await fetch(`${FAKE_PROWLARR_URL}/__web`)).json()) as { requests: WebRequest[] }).requests;

/** Кукі доступу з відповіді на натискання: `slate_prowlarr=<ключ>`. */
const accessCookie = (setCookie: string): string => (/slate_prowlarr=[^;]+/.exec(setCookie) ?? [""])[0];

async function click(request: import("@playwright/test").APIRequestContext) {
  const response = await request.post(`${API_URL}/board/prowlarr/access`, { headers: { Origin: API_URL } });
  expect(response.status()).toBe(200);
  const cookie = accessCookie(response.headers()["set-cookie"] ?? "");
  expect(cookie).not.toBe("");
  return { cookie, body: (await response.json()) as { url: string } };
}

test.beforeEach(async () => {
  await fetch(`${FAKE_PROWLARR_URL}/__web`, { method: "DELETE" });
});

test("без натискання адреса Prowlarr закрита, а Prowlarr нічого не бачить", async ({ request }) => {
  const response = await request.get(`${PROWLARR_PROXY_URL}/`);
  expect(response.status()).toBe(403);
  expect(await response.text()).toContain("Доступ до Prowlarr закрито");
  expect(await webRequests()).toEqual([]);
});

test("натискання → Prowlarr без другого входу; закриття → знову закрито", async ({ request }) => {
  const { cookie, body } = await click(request);
  expect(new URL(body.url).port).toBe(new URL(PROWLARR_PROXY_URL).port);

  const page = await request.get(`${PROWLARR_PROXY_URL}/`, { headers: { Cookie: cookie, Authorization: "Basic eDp5" } });
  expect(page.status()).toBe(200);
  expect(await page.text()).toContain("<title>Prowlarr</title>");
  // Кукі Prowlarr до браузера не доходять.
  expect(page.headers()["set-cookie"]).toBeUndefined();
  const seen = (await webRequests()).filter((entry) => entry.path === "/").at(-1);
  expect(seen?.cookie).toBe("ProwlarrAuth=e2e-prowlarr-session");
  expect(seen?.authorization).toBeNull();

  expect((await request.delete(`${API_URL}/board/prowlarr/access`, { headers: { Cookie: cookie, Origin: API_URL } })).status()).toBe(204);
  expect((await request.get(`${PROWLARR_PROXY_URL}/`, { headers: { Cookie: cookie } })).status()).toBe(403);
});

test("тіло й метод доходять до Prowlarr, а пароль slate до браузера — ні", async ({ request }) => {
  const { cookie, body } = await click(request);
  const sent = await request.post(`${PROWLARR_PROXY_URL}/settings`, { headers: { Cookie: cookie }, data: '{"name":"Nyaa"}' });
  expect(sent.status()).toBe(200);
  expect((await webRequests()).some((entry) => entry.method === "POST" && entry.body === '{"name":"Nyaa"}')).toBe(true);
  expect(JSON.stringify(body)).not.toContain(PROWLARR_LOGIN_PASSWORD);
  expect(await sent.text()).not.toContain(PROWLARR_LOGIN_PASSWORD);
  await request.delete(`${API_URL}/board/prowlarr/access`, { headers: { Cookie: cookie, Origin: API_URL } });
});

test("кабінет каже, що Prowlarr з борди доступний, і не віддає ключів", async ({ request }) => {
  const response = await request.get(`${API_URL}/board/account`);
  expect(response.status()).toBe(200);
  const text = await response.text();
  expect((JSON.parse(text) as { prowlarr: unknown }).prowlarr).toEqual({ available: true, command: null });
  expect(text).not.toContain(PROWLARR_LOGIN_PASSWORD);
  expect(text).not.toContain("e2e-fake-prowlarr-key");
});
