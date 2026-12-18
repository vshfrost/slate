# Майстер `slate setup`

`slate setup` веде по кроках у консолі й пише відповіді в `/etc/slate/slate.env` (права 0600). Запускай від root: теки й ufw
потребують прав.

| Крок | Що робить | Ключі в `slate.env` |
|---|---|---|
| `network` | LAN IP сервера (з `ip -j addr`), порти Jellyfin (8096) і TorrServer (8090) | `SLATE_LAN_IP`, `SLATE_LAN_CIDR`, `SLATE_JELLYFIN_PORT`, `SLATE_TORRSERVER_PORT` |
| `folders` | теки медіа, скачувань і `.strm`; власник `slate`, група qBittorrent, права `2775` | `SLATE_MEDIA_DIR`, `SLATE_DOWNLOADS_DIR`, `SLATE_STRM_DIR`, `SLATE_QBIT_GROUP` |
| `firewall` | `ufw allow from <LAN> to any port <порт> proto tcp` для Jellyfin і TorrServer | — (бере `SLATE_LAN_CIDR` і порти з `network`) |

```bash
slate setup             # усі кроки по черзі
slate setup folders     # лише один крок; невідомий крок → список доступних, код виходу 2
```

- Крок, чиї ключі вже задані, показує значення й питає «Лишити як є?». Секрети показуються як `(задано)`.
- Адреса з DHCP (скінченний строк оренди в `ip addr`) → попередження закріпити її на роутері чи статично.
- Решта рядків і коментарі `slate.env` лишаються; пишуться тільки ключі кроку. Значення з пробілом чи `#` беруться в лапки.
- `firewall` не вмикає ufw (`ufw enable` — вручну) і не дублює правила: наявне правило пропускається. Спершу пройди `network`.
- Секрети в майстер вводяться без відлуння (`getpass`) і ніколи не виводяться назад. Доки кроки сервісів (SL-33…SL-36) не
  додали своїх, секретів майстер не питає.

## Без розмови (тести)

`slate setup [крок] --answers відповіді.json` бере відповіді з JSON за ключем питання: `{"SLATE_LAN_IP": "192.168.1.20",
"keep:network": false, "firewall:apply": true}`. Ключ питання — ключ налаштування; `keep:<крок>` — «лишити крок», `keep:<КЛЮЧ>` —
«лишити секрет», `firewall:apply` — «додати правила». Питання без відповіді бере типове значення, без типового — помилка з назвою
питання. Те саме питання вдруге (відповідь не пройшла перевірку) — помилка, цикл не крутиться.

## Новий крок

Крок — `Step(name, title, keys, run)` у `application/setup/steps.py`; `run` питає через `ctx.ask` / `ctx.secret`, пише
`ctx.save({...})`. Системні дії (теки, ufw, мережа) — через порт з `application/ports/setup.py` і його адаптер в
`infrastructure/setup/`; сценарій BDD — у `tests/acceptance/features/setup_*.feature`.
