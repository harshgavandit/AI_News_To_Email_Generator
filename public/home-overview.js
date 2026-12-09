const overviewByDocument = new WeakMap();

export function readHomeOverview() {
  const page = document;
  let request = overviewByDocument.get(page);
  if (!request) {
    request = fetch("/api/home/overview", {
      credentials: "omit",
      signal: AbortSignal.timeout(8_000),
    }).then(async (response) => {
      if (!response.ok) return null;
      const data = await response.json();
      return data?.headlines && data.wire && Array.isArray(data.trending) ? data : null;
    }).catch(() => null);
    overviewByDocument.set(page, request);
  }
  return request;
}
