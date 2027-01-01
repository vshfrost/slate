import { expect, test } from "@playwright/test";

const MAIN_GENRES = [
  "Action",
  "Adventure",
  "Animation",
  "Anime",
  "Biography",
  "Children",
  "Comedy",
  "Crime",
  "Documentary",
  "Drama",
  "Family",
  "Fantasy",
  "History",
  "Horror",
  "Music",
  "Mystery",
  "Romance",
  "Science Fiction",
  "Sports",
  "Thriller",
  "War",
  "Western",
];

test("невідомий жанр у genre → 422 у єдиному форматі помилок", async ({ request }) => {
  const response = await request.get("/board/titles", { params: { genre: "Space Cowboys" } });
  expect(response.status()).toBe(422);
  expect(Object.keys(await response.json()).sort()).toEqual(["code", "correlation_id", "field_errors", "message"]);
});

test("GET /board/genres віддає лише основні жанри за абеткою, а кожен із них приймає genre", async ({ request }) => {
  const response = await request.get("/board/genres");
  expect(response.status()).toBe(200);
  const body = (await response.json()) as { items: string[] };
  expect(Object.keys(body)).toEqual(["items"]);
  expect(body.items).toEqual([...body.items].sort());
  for (const name of body.items) {
    expect(MAIN_GENRES).toContain(name);
  }
  for (const name of MAIN_GENRES) {
    const wall = await request.get("/board/titles", { params: { genre: name } });
    expect(wall.status(), `genre=${name}`).toBe(200);
  }
});
