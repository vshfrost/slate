import { expect, test } from "@playwright/test";

import { API_URL, FAKE_QBIT_URL, QBIT_LOGIN_PASSWORD, QBIT_PROXY_URL } from "../support/stack";

type WebRequest = { method: string; path: string; cookie: string; authorization: string | null; body: string };
const webRequests = async (): Promise<WebRequest[]> =>
  ((await (await fetch(`${FAKE_QBIT_URL}/__web`)).json()) as { requests: WebRequest[] }).requests;

/** Кукі доступу з відповіді на натискання: `slate_qbittorrent=<ключ>`. */
const accessCookie = (setCookie: string): string => (/slate_qbittorrent=[^;]+/.exec(setCookie) ?? [""])[0];

async function click(request: import("@playwright/test").APIRequestContext) {
  const response = await request.post(`${API_URL}/board/qbittorrent/access`, { headers: { Origin: API_URL } });
  expect(response.status()).toBe(200);
  const cookie = accessCookie(response.headers()["set-cookie"] ?? "");
  expect(cookie).not.toBe("");
  return { cookie, body: (await response.json()) as { url: string } };
}

test.beforeEach(async () => {
  await fetch(`${FAKE_QBIT_URL}/__requests`, { method: "DELETE" });
  await fetch(`${FAKE_QBIT_URL}/__web`, { method: "DELETE" });
});

test("без натискання адреса qBittorrent закрита, а qBittorrent нічого не бачить", async ({ request }) => {
  const response = await request.get(`${QBIT_PROXY_URL}/`);
  expect(response.status()).toBe(403);
  expect(await response.text()).toContain("Доступ до qBittorrent закрито");
  // Власні виклики slate (вхід, опитування черги) бувають завжди; перевіряємо, що запит із проксі не дійшов.
  expect((await webRequests()).filter((entry) => entry.path === "/")).toEqual([]);
});

test("натискання → qBittorrent без другого входу; закриття → знову закрито", async ({ request }) => {
  const { cookie, body } = await click(request);
  expect(new URL(body.url).port).toBe(new URL(QBIT_PROXY_URL).port);

  const page = await request.get(`${QBIT_PROXY_URL}/`, { headers: { Cookie: cookie, Authorization: "Basic eDp5" } });
  expect(page.status()).toBe(200);
  expect(await page.text()).toContain("<title>qBittorrent</title>");
  // Кукі qBittorrent до браузера не доходять.
  expect(page.headers()["set-cookie"]).toBeUndefined();
  const seen = (await webRequests()).filter((entry) => entry.path === "/").at(-1);
  expect(seen?.cookie).toBe("SID=e2e");
  expect(seen?.authorization).toBeNull();

  expect((await request.delete(`${API_URL}/board/qbittorrent/access`, { headers: { Cookie: cookie, Origin: API_URL } })).status()).toBe(204);
  expect((await request.get(`${QBIT_PROXY_URL}/`, { headers: { Cookie: cookie } })).status()).toBe(403);
});

test("пауза й ліміт швидкості доходять до qBittorrent, а налаштування й плагіни пошуку — ні", async ({ request }) => {
  const { cookie, body } = await click(request);
  const headers = { Cookie: cookie };
  const pause = await request.post(`${QBIT_PROXY_URL}/api/v2/torrents/pause`, { headers, data: "hashes=abc" });
  expect(pause.status()).toBe(200);
  const limit = await request.post(`${QBIT_PROXY_URL}/api/v2/transfer/setDownloadLimit`, { headers, data: "limit=1048576" });
  expect(limit.status()).toBe(200);
  const sent = await webRequests();
  expect(sent.some((entry) => entry.path === "/api/v2/torrents/pause" && entry.body === "hashes=abc")).toBe(true);
  expect(sent.some((entry) => entry.path === "/api/v2/transfer/setDownloadLimit" && entry.body === "limit=1048576")).toBe(true);

  await fetch(`${FAKE_QBIT_URL}/__web`, { method: "DELETE" });
  for (const [method, path] of [
    ["GET", "/views/preferences.html"],
    ["GET", "/api/v2/app/preferences"],
    ["POST", "/api/v2/app/setPreferences"],
    ["POST", "/api/v2/search/installPlugin"],
    ["POST", "/api/v2/torrents/add"],
    ["POST", "/api/v2/torrents/delete"],
  ] as const) {
    const refused = await request.fetch(`${QBIT_PROXY_URL}${path}`, { method, headers, data: method === "POST" ? "x=1" : undefined });
    expect(refused.status(), `${method} ${path}`).toBe(403);
  }
  expect(await webRequests()).toEqual([]);

  expect(JSON.stringify(body)).not.toContain(QBIT_LOGIN_PASSWORD);
  await request.delete(`${API_URL}/board/qbittorrent/access`, { headers: { Cookie: cookie, Origin: API_URL } });
});

test("кабінет каже, що qBittorrent з борди доступний, і не віддає пароля", async ({ request }) => {
  const response = await request.get(`${API_URL}/board/account`);
  expect(response.status()).toBe(200);
  const text = await response.text();
  expect((JSON.parse(text) as { qbittorrent: unknown }).qbittorrent).toEqual({ available: true, command: null });
  expect(text).not.toContain(QBIT_LOGIN_PASSWORD);
});
