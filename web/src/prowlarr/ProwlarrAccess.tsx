import { createServiceAccess } from "../access/ServiceAccess";

// Доступ до Prowlarr (docs/prowlarr-board.md): устрій спільний з qBittorrent, див. access/ServiceAccess.tsx.
const prowlarr = createServiceAccess({ access: "/board/prowlarr/access", name: "Prowlarr" });

export { SIGNAL_MS, WATCH_MS } from "../access/ServiceAccess";
export const ProwlarrAccessProvider = prowlarr.Provider;
export const useProwlarr = prowlarr.useService;
