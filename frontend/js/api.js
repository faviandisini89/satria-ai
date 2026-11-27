export class ApiError extends Error {
  constructor(message, status = 0, kind = "server") {
    super(message);
    this.status = status;
    this.kind = kind;
  }
}

function detailText(detail) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) return detail.map((d) => d.msg || String(d)).join("; ");
  return "";
}

async function request(path, { method = "GET", body, signal, timeout = 20000, blob = false } = {}) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort("timeout"), timeout);
  const onAbort = () => ctl.abort("cancel");
  if (signal) signal.addEventListener("abort", onAbort, { once: true });
  try {
    const res = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctl.signal,
    });
    if (!res.ok) {
      let msg = "";
      try { msg = detailText((await res.json()).detail); } catch { /* body is not JSON */ }
      const fallback = res.status === 404 ? "Data tidak ditemukan." : res.status === 429
        ? "Terlalu banyak permintaan. Coba lagi sebentar lagi." : "Server mengalami masalah. Coba lagi nanti.";
      throw new ApiError(msg || fallback, res.status, res.status === 429 ? "rate" : res.status >= 500 ? "server" : "request");
    }
    return blob ? await res.blob() : await res.json();
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (ctl.signal.aborted) {
      throw new ApiError(ctl.signal.reason === "cancel" ? "Permintaan dibatalkan." : "Server terlalu lama merespons.", 0,
        ctl.signal.reason === "cancel" ? "cancel" : "timeout");
    }
    throw new ApiError("Tidak dapat menghubungi server. Periksa koneksi internet Anda.", 0, "network");
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", onAbort);
  }
}

export const api = {
  get: (path, opts) => request(path, opts),
  post: (path, body, opts) => request(path, { ...opts, method: "POST", body }),
  blob: (path, body, opts) => request(path, { ...opts, method: "POST", body, blob: true }),
};
