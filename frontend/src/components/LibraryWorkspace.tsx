import { useMemo, useState } from "react";
import { ArrowRight, Copy, FolderOpen, History, Search, Trash2 } from "lucide-react";
import type { LibraryEntryDTO, QtBridge } from "../types";

export function LibraryWorkspace({
  bridge,
  entries,
}: {
  bridge: QtBridge | null;
  entries: LibraryEntryDTO[];
}) {
  const [search, setSearch] = useState("");

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => {
      const joined = (e.outputs || []).join(" ").toLowerCase();
      return joined.includes(q) || (e.operation || "").toLowerCase().includes(q);
    });
  }, [entries, search]);

  return (
    <div className="flex h-full flex-col gap-3 overflow-hidden">
      <div className="flex items-center justify-between gap-2 shrink-0">
        <div>
          <h1 className="text-[16px] font-semibold tracking-tight text-[var(--text)]">Geçmiş</h1>
          <p className="text-[12px] text-[var(--muted)]">
            {entries.length} tamamlanan işlem
          </p>
        </div>

        <button
          onClick={() => bridge?.clearLibrary()}
          disabled={entries.length === 0}
          className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-2.5 text-[12px] text-[var(--muted)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] disabled:opacity-40 cursor-pointer"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Temizle
        </button>
      </div>

      <div className="relative shrink-0">
        <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--muted)]" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Geçmişte ara…"
          className="h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] pl-9 pr-3 text-[12.5px] text-[var(--text)] placeholder:text-[var(--muted)] focus:border-[var(--accent)] focus:outline-none"
        />
      </div>

      <div className="flex-1 overflow-y-auto space-y-2 pr-0.5">
        {filtered.length === 0 ? (
          <div className="flex h-full min-h-[200px] flex-col items-center justify-center gap-2 rounded-2xl border border-[var(--border)] bg-[var(--surface)] text-center px-6">
            <History className="h-6 w-6 text-[var(--muted)]" strokeWidth={1.5} />
            <div className="text-[13.5px] font-medium text-[var(--text-soft)]">Kayıt bulunamadı</div>
            <p className="text-[12px] text-[var(--muted)]">
              Dönüştürdüğünüz ve indirdiğiniz dosyalar burada görünür.
            </p>
          </div>
        ) : (
          filtered.map((item, idx) => {
            const outs = (item.outputs || []).filter(Boolean);
            return (
              <div
                key={`${item.timestamp}-${idx}`}
                className="card-hi flex flex-col gap-2 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-[12.5px] font-semibold text-[var(--text)]">
                    {item.operation}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] tabular text-[var(--muted)]">
                    {item.timestamp}
                  </span>
                </div>

                {outs.length > 0 && (
                  <div className="flex flex-col gap-1.5">
                    {outs.map((out, oIdx) => {
                      const fname = out.split(/[\\/]/).pop() || out;
                      const isUrl = out.startsWith("http://") || out.startsWith("https://");
                      return (
                        <div
                          key={`${out}-${oIdx}`}
                          className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-1.5"
                        >
                          <div className="min-w-0">
                            <div className="truncate text-[12px] font-medium text-[var(--text)]">
                              {fname}
                            </div>
                          </div>
                          <div className="flex items-center gap-1 shrink-0">
                            {!isUrl && (
                              <>
                                <button
                                  onClick={() => bridge?.sendDownloadToBench(out)}
                                  className="inline-flex h-6 items-center gap-1 rounded-md border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2 text-[11px] font-semibold text-[var(--accent)] cursor-pointer"
                                >
                                  <span>Aç</span>
                                  <ArrowRight className="h-3 w-3" />
                                </button>
                                <button
                                  onClick={() => bridge?.revealPath(out)}
                                  className="grid h-6 w-6 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                                  title="Klasörde göster"
                                >
                                  <FolderOpen className="h-3.5 w-3.5" />
                                </button>
                              </>
                            )}
                            <button
                              onClick={() => bridge?.copyPathText(out)}
                              className="grid h-6 w-6 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                              title="Yolu kopyala"
                            >
                              <Copy className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
