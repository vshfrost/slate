import { Progress } from "../ui/Progress";
import * as fmt from "./format";
import type { Download } from "./types";

// Скачування вибраної роздачі: відсоток, швидкість, час до кінця й стан ремуксу.
export function DownloadBlock({ download }: { download: Download }) {
  const done = download.percent >= 100;
  return (
    <div role="group" aria-label="Скачування" className="mt-4 grid max-w-md gap-2">
      <Progress label="Скачування" value={download.percent} />
      <p>{download.percent}%</p>
      {!done && <p className="text-muted">Швидкість: {fmt.transfer(download.speed)}</p>}
      {!done && <p className="text-muted">Лишилось: {fmt.remaining(download.eta)}</p>}
      <p className="text-muted">Ремукс: {fmt.remuxLive(download.remux)}</p>
    </div>
  );
}
