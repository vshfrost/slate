# Адаптер зовнішнього сервісу

Рецепт на прикладі Jellyfin (каталог назв). Новий сервіс (Prowlarr, qBittorrent, Jellyfin…) додавай так само, по кроках.
Приклад змерджених PR — у `docs/agent-training/`, якщо тека вже є.

## Кроки

1. **Порт** — `app/application/ports/<назва>.py`: `Protocol` з методами мовою домену й власний виняток
   недоступності (`CatalogUnavailable`). Текст винятка без адрес і ключів. Порт не імпортує `infrastructure`.
2. **Адаптер** — `app/infrastructure/<назва>/<сервіс>.py`: клас, що виконує порт. Мережа — лише тут. Збої сервісу
   перетворюй на виняток порту; не прокидай далі помилки HTTP-клієнта.
3. **Налаштування й збирання** — поля в `app/bootstrap/settings.py` (ключ — `SecretStr`), створення адаптера в
   `app/bootstrap/container.py`. Use case-и отримують порт, а не адаптер.
4. **Фейк для BDD** — `app/tests/support/<назва>.py`: клас з тим самим портом; віддає задане тестом і запамʼятовує
   виклики. Мережі нема.
5. **Фейк для E2E** — `e2e/fakes/fake-<сервіс>.mjs`: справжній HTTP-сервер. `POST /__<що>` — тест задає відповіді,
   `GET /__requests` віддає прийняті запити, `DELETE /__requests` очищає. Додай сервіс у `infra/compose.e2e.yaml`
   (порт `127.0.0.1:180xx`) і помічник у `e2e/support/stack.ts`.
6. Шари перевіряє `uv --directory app run lint-imports`: `infrastructure` не імпортується з `application` і `domain`.

## Які тести писати

| Що | Вид | Де |
|---|---|---|
| Use case працює з портом: успіх, «сервіс недоступний», порожня відповідь | BDD з фейком порту | `app/tests/acceptance/` |
| Адаптер говорить з сервісом правильно: адреса, параметри, розбір відповіді, збій → виняток порту | E2E з фейковим сервісом | `e2e/tests/` |
| Ключ чи адреса сервісу не потрапляють у відповідь чату й логи | E2E | `e2e/tests/` |

Окремих тестів адаптера (integration, contract) не пиши: див. [testing.md](testing.md). Тести пиши раніше за код
(test-first, див. там же).

Виняток — канал `telegram` (`TelegramMessenger` і `TelegramUpdates`): крім E2E з `e2e/fakes/fake-telegram.mjs`, його
перевіряє BDD (`features/telegram_*.feature`) з фейковим Bot API `tests/support/bot_api.py`, що стає на місце
`urllib.request.urlopen`.

## Код з репо

Порт, `app/application/ports/media.py`:

```python
class CatalogUnavailable(Exception):
    """Каталог назв не відповів. Текст без адрес і ключів."""

class TitleCatalog(Protocol):
    async def find(self, title: str, year: int | None, language: str) -> TitleMatch | None: ...
```

Адаптер, `app/infrastructure/media/jellyfin_catalog.py`: порожній ключ і збій HTTP стають винятком порту.

```python
async def _search(self, kind: Kind, info: dict[str, Any], language: str) -> list[RemoteTitle]:
    if not self._api_key:
        raise CatalogUnavailable("Ключ Jellyfin не задано")
```

Збирання, `app/bootstrap/catalog.py` (його викликають контейнер і `bootstrap.import_legacy`):

```python
return JellyfinCatalog(
    base_url=str(settings.jellyfin_url),
    api_key=settings.jellyfin_api_key.get_secret_value(),
    timeout=settings.catalog_timeout_seconds,
    ...
)
```

Фейк у E2E, `e2e/fakes/fake-jellyfin.mjs`: запам'ятовує запити й віддає їх тесту.

```js
if (url.pathname === "/__requests") {
  if (req.method === "DELETE") requests = [];
  return send(res, 200, { requests });
}
```
