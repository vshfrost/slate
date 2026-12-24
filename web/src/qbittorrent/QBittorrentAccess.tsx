import { createServiceAccess } from "../access/ServiceAccess";

// Доступ до qBittorrent (docs/qbittorrent-board.md): ті самі правила, що для Prowlarr, див. access/ServiceAccess.tsx.
const qbittorrent = createServiceAccess({ access: "/board/qbittorrent/access", name: "qBittorrent" });

export const QBittorrentAccessProvider = qbittorrent.Provider;
export const useQBittorrent = qbittorrent.useService;
