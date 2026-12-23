export type RemoveMode = "stream" | "files" | "torrent";
// queued — прибирання в черзі воркера, removed — зроблено, gone — роздачі вже нема, failed — збій.
export type RemoveResult = "queued" | "removed" | "gone" | "failed";

// Роздача називається hash, а не місцем у списку: список міг змінитися.
export async function removeRelease(hash: string, mode: RemoveMode): Promise<RemoveResult> {
  try {
    const response = await fetch(`/board/releases/${encodeURIComponent(hash)}/remove`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ mode }),
    });
    if (response.status === 202) return "queued";
    if (response.ok) return "removed";
    return response.status === 404 ? "gone" : "failed";
  } catch {
    return "failed";
  }
}
