import { useEffect, useState } from "react";
import {
  ArrowRight,
  Check,
  FolderOpen,
  Gamepad2,
  Loader2,
  Pause,
  Play,
  ShieldCheck,
  Trash2,
  X,
} from "lucide-react";
import { cn } from "../lib/utils";
import type {
  ActiveJobDTO,
  AppSettingsDTO,
  HfStateDTO,
  EngineStateDTO,
  QtBridge,
  ShaResultDTO,
  WebProbeDTO,
} from "../types";

function fmtBytes(n?: number | null): string {
  if (!n || n <= 0) return "—";
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

function fmtSpeed(bps?: number | null): string {
  if (!bps || bps <= 0) return "";
  if (bps >= 1024 * 1024) return `${(bps / (1024 * 1024)).toFixed(1)} MB/sn`;
  return `${Math.round(bps / 1024)} KB/sn`;
}

export function DownloadsPopover({
  bridge,
  engine,
  settings,
  webProbe,
  webDownload,
  hf,
  shaResult,
  busy,
  activeJobs,
  statusText,
  onClose,
  onSentToBench,
}: {
  bridge: QtBridge | null;
  engine: EngineStateDTO;
  settings: AppSettingsDTO;
  webProbe: WebProbeDTO;
  webDownload?: { active: boolean; label: string };
  hf: HfStateDTO;
  shaResult: ShaResultDTO | null;
  busy: boolean;
  activeJobs?: ActiveJobDTO[];
  statusText?: string;
  onClose: () => void;
  onSentToBench: () => void;
}) {
  const [urlInput, setUrlInput] = useState("");
  const [selectedWebIds, setSelectedWebIds] = useState<number[]>([]);
  const [selectedHfUrls, setSelectedHfUrls] = useState<string[]>([]);
  const [webMode, setWebMode] = useState<"photos" | "video" | "audio" | "thumbnail">("photos");
  const [webHeight, setWebHeight] = useState<number>(1080);
  const [shaTargetPath, setShaTargetPath] = useState<string | null>(null);
  const [shaExpected, setShaExpected] = useState("");

  useEffect(() => {
    const items = webProbe.items || [];
    if (items.length > 0) {
      setSelectedWebIds(items.map((it) => it.id));
    } else {
      setSelectedWebIds([]);
    }
    if (webProbe.suggestedMode) {
      setWebMode(webProbe.suggestedMode);
    }
    if (webProbe.availableHeights && webProbe.availableHeights.length > 0) {
      setWebHeight(webProbe.availableHeights[0]);
    }
  }, [webProbe.probeSeq, webProbe.url]);

  useEffect(() => {
    const files = hf.repo?.files || [];
    setSelectedHfUrls(files.filter((f) => f.recommended || f.selected).map((f) => f.url));
  }, [hf.repo?.id]);

  const handleSubmit = () => {
    const trimmed = urlInput.trim();
    if (!trimmed) return;
    bridge?.submitSmartUrl(trimmed);
    setUrlInput("");
  };

  const toggleWebItem = (id: number) => {
    setSelectedWebIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const toggleHfFile = (url: string) => {
    setSelectedHfUrls((prev) =>
      prev.includes(url) ? prev.filter((x) => x !== url) : [...prev, url]
    );
  };

  const downloads = engine.downloads.filter((d) => !d.inTrash);
  const hasWebItems = (webProbe.items || []).length > 0;
  const canStartWeb = !busy && (!hasWebItems || selectedWebIds.length > 0);

  return (
    <div
      className="fixed right-3 top-[54px] z-40 flex w-[360px] max-w-[calc(100vw-24px)] max-h-[calc(100vh-76px)] flex-col gap-3 overflow-y-auto rounded-2xl border border-[var(--accent-border)] bg-[var(--surface)] p-3.5 shadow-2xl"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-[13px] font-semibold text-[var(--text)] truncate">
            İndirmeler ve İşlemler
          </span>
          <button
            onClick={() => bridge?.toggleGameMode(!settings.game_mode_enabled)}
            className={cn(
              "inline-flex h-6 items-center gap-1 rounded-md border px-2 text-[10.5px] font-medium cursor-pointer shrink-0",
              engine.activeGame
                ? "border-[var(--warn)]/40 bg-[var(--warn-soft)] text-[var(--warn)]"
                : settings.game_mode_enabled
                  ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-[var(--border)] bg-[var(--surface-2)] text-[var(--muted)]"
            )}
            title="Oyun açılınca indirme hızını otomatik kısar"
          >
            <Gamepad2 className="h-3 w-3" />
            <span>
              {engine.activeGame
                ? `${engine.activeGame}`
                : settings.game_mode_enabled
                  ? "Ping"
                  : "Kapalı"}
            </span>
          </button>
        </div>

        <button
          onClick={onClose}
          className="grid h-7 w-7 place-items-center rounded-lg text-[var(--muted)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer shrink-0"
          title="Kapat"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* Live Active Conversion / Tool Job Banner */}
      {busy && (
        <div className="flex items-center gap-2 rounded-xl border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-2 text-[12px] font-medium text-[var(--accent)]">
          <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
          <span className="truncate">{statusText || "İşlem devam ediyor…"}</span>
        </div>
      )}

      {/* Live Conversion / Tool Jobs Progress */}
      {activeJobs && activeJobs.length > 0 && (
        <div className="flex flex-col gap-1.5">
          {activeJobs.map((job) => (
            <div
              key={job.id}
              className="flex flex-col gap-1.5 rounded-xl border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-2"
            >
              <div className="flex items-center justify-between gap-2 text-[11.5px] font-semibold text-[var(--accent)]">
                <span className="truncate">{job.label}</span>
                <span className="font-mono shrink-0">
                  {job.status === "done" ? "Tamamlandı" : job.status === "error" ? "Hata" : `%${job.percent}`}
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg)]/60">
                <div
                  className="h-full rounded-full bg-[var(--accent)] transition-all duration-300"
                  style={{ width: `${Math.max(4, Math.min(100, job.percent))}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Live Social Download Banner */}
      {webDownload?.active && (
        <div className="flex items-center gap-2 rounded-xl border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-2 text-[12px] font-medium text-[var(--accent)]">
          <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
          <span className="truncate">{webDownload.label || "Medya indiriliyor…"}</span>
        </div>
      )}

      {/* Smart URL Input */}
      <div className="flex h-10 items-center gap-2 rounded-xl border border-[var(--border-strong)] bg-[var(--input)] px-3">
        <input
          type="text"
          value={urlInput}
          onChange={(e) => setUrlInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") handleSubmit();
          }}
          placeholder="YouTube, Instagram, HF veya dosya linki…"
          className="flex-1 min-w-0 bg-transparent text-[12.5px] text-[var(--text)] placeholder:text-[var(--muted)] outline-none"
        />
        <button
          onClick={handleSubmit}
          disabled={!urlInput.trim()}
          className="h-7 shrink-0 rounded-lg bg-[var(--accent)] px-3 text-[12px] font-bold text-[var(--accent-fg)] disabled:opacity-40 cursor-pointer"
        >
          İndir
        </button>
      </div>

      {/* Live Download Engine Error (if any) */}
      {engine.error && (
        <div className="rounded-xl border border-[var(--danger)]/35 bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
          İndirme motoru: {engine.error}
        </div>
      )}

      {/* Social Media Probe Card */}
      {(webProbe.loading || webProbe.url || webProbe.errorMessage) && (
        <div className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              {webProbe.loading && <Loader2 className="h-3.5 w-3.5 animate-spin text-[var(--accent)] shrink-0" />}
              <span className="truncate text-[12.5px] font-semibold text-[var(--text)]">
                {webProbe.loading
                  ? "Bağlantı inceleniyor…"
                  : webProbe.title || webProbe.platformLabel || "Sosyal Medya"}
              </span>
            </div>
            <button
              onClick={() => bridge?.clearWebProbe()}
              className="text-[11px] text-[var(--muted)] hover:text-[var(--text)] cursor-pointer shrink-0"
            >
              Kapat
            </button>
          </div>

          {webProbe.errorMessage && (
            <div className="text-[11.5px] text-[var(--danger)]">{webProbe.errorMessage}</div>
          )}

          {!webProbe.loading && webProbe.url && !webProbe.errorMessage && (
            <>
              {(webProbe.availableModes || []).length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {(webProbe.availableModes || []).map((m) => (
                    <button
                      key={m}
                      onClick={() => setWebMode(m)}
                      className={cn(
                        "rounded-md px-2 py-0.5 text-[11px] font-medium cursor-pointer border",
                        webMode === m
                          ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                          : "border-[var(--border)] bg-[var(--surface)] text-[var(--muted)]"
                      )}
                    >
                      {m === "photos"
                        ? "Fotoğraf"
                        : m === "video"
                          ? "Video"
                          : m === "audio"
                            ? "MP3 Ses"
                            : "Kapak"}
                    </button>
                  ))}
                </div>
              )}

              {webMode === "video" && (webProbe.availableHeights || []).length > 0 && (
                <select
                  value={webHeight}
                  onChange={(e) => setWebHeight(Number(e.target.value))}
                  className="h-8 rounded-lg border border-[var(--border)] bg-[var(--input)] px-2 text-[12px] text-[var(--text)]"
                >
                  {(webProbe.availableHeights || []).map((h) => (
                    <option key={h} value={h}>
                      {h}p
                    </option>
                  ))}
                </select>
              )}

              {hasWebItems && (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-[11px] text-[var(--muted)]">
                    <span>{selectedWebIds.length} / {webProbe.items!.length} medya seçili</span>
                    <div className="flex gap-2">
                      <button
                        onClick={() => setSelectedWebIds(webProbe.items!.map((x) => x.id))}
                        className="text-[var(--accent)] font-medium cursor-pointer"
                      >
                        Tümü
                      </button>
                      <button
                        onClick={() => setSelectedWebIds([])}
                        className="hover:text-[var(--text)] cursor-pointer"
                      >
                        Hiçbiri
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 max-h-[140px] overflow-y-auto">
                    {webProbe.items!.map((it) => {
                      const active = selectedWebIds.includes(it.id);
                      return (
                        <button
                          key={it.id}
                          onClick={() => toggleWebItem(it.id)}
                          className={cn(
                            "flex items-center justify-between rounded-lg border px-2 py-1.5 text-left text-[11.5px] cursor-pointer",
                            active
                              ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text)]"
                              : "border-[var(--border)] bg-[var(--surface)] text-[var(--muted)]"
                          )}
                        >
                          <span className="truncate pr-1">{it.label}</span>
                          {active && <Check className="h-3 w-3 shrink-0 text-[var(--accent)]" />}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              <button
                disabled={!canStartWeb || Boolean(webDownload?.active)}
                onClick={() =>
                  bridge?.downloadWeb(
                    webProbe.url,
                    webMode,
                    webHeight,
                    hasWebItems ? JSON.stringify(selectedWebIds) : "[]"
                  )
                }
                className="inline-flex h-8 w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--accent)] text-[12px] font-bold text-[var(--accent-fg)] disabled:opacity-45 cursor-pointer"
              >
                {webDownload?.active && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                <span>
                  {webDownload?.active
                    ? "İndiriliyor…"
                    : hasWebItems
                      ? `Seçilenleri İndir (${selectedWebIds.length})`
                      : "Medyayı İndir"}
                </span>
              </button>
            </>
          )}
        </div>
      )}

      {/* Hugging Face Repo Picker */}
      {(hf.loading || hf.repo || hf.error) && (
        <div className="rounded-xl border border-[var(--border-strong)] bg-[var(--surface-2)] p-3 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-[12.5px] font-semibold text-[var(--text)]">
              {hf.loading ? "Hugging Face taranıyor…" : hf.repo?.id || "Hugging Face"}
            </span>
            <button
              onClick={() => bridge?.clearHfRepo()}
              className="text-[11px] text-[var(--muted)] hover:text-[var(--text)] cursor-pointer shrink-0"
            >
              Kapat
            </button>
          </div>
          {hf.error && <div className="text-[11.5px] text-[var(--danger)]">{hf.error}</div>}
          {hf.repo && (
            <>
              <div className="max-h-[140px] space-y-1 overflow-y-auto">
                {hf.repo.files.map((f) => {
                  const active = selectedHfUrls.includes(f.url);
                  return (
                    <button
                      key={f.url}
                      onClick={() => toggleHfFile(f.url)}
                      className={cn(
                        "flex w-full items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-left text-[11.5px] cursor-pointer",
                        active
                          ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--text)]"
                          : "border-[var(--border)] bg-[var(--surface)] text-[var(--muted)]"
                      )}
                    >
                      <span className="font-mono truncate">{f.name}</span>
                      <span className="tabular font-mono text-[11px] shrink-0">{fmtBytes(f.size)}</span>
                    </button>
                  );
                })}
              </div>
              <button
                disabled={selectedHfUrls.length === 0 || busy}
                onClick={() =>
                  bridge?.downloadHfFiles(JSON.stringify(selectedHfUrls), hf.repo!.repo)
                }
                className="h-8 w-full rounded-lg bg-[var(--accent)] text-[12px] font-bold text-[var(--accent-fg)] disabled:opacity-40 cursor-pointer"
              >
                32x Kuyruğa Ekle ({selectedHfUrls.length})
              </button>
            </>
          )}
        </div>
      )}

      {/* Downloads Queue List */}
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between px-0.5 text-[11.5px] text-[var(--muted)]">
          <span>
            {downloads.length === 0
              ? "Aktif indirme yok"
              : `${engine.activeCount} aktif · ${downloads.length} toplam`}
          </span>
          {engine.totalSpeedBps > 0 && (
            <span className="font-mono font-semibold tabular text-[var(--accent)]">
              {fmtSpeed(engine.totalSpeedBps)}
            </span>
          )}
        </div>

        <div className="max-h-[220px] space-y-1.5 overflow-y-auto pr-0.5">
          {downloads.map((d) => {
            const done = d.status === "completed";
            const active =
              d.status === "downloading" ||
              d.status === "connecting" ||
              d.status === "retrying" ||
              d.status === "processing";
            const pct = typeof d.percent === "number" ? Math.min(100, Math.max(0, d.percent)) : 0;
            const filePath = d.path || "";
            const shaOpen = shaTargetPath !== null && shaTargetPath === filePath;
            const currentSha = shaResult && shaResult.path === filePath ? shaResult : null;

            return (
              <div
                key={d.id}
                className="rounded-xl border border-[var(--border)] bg-[var(--surface-2)] overflow-hidden"
              >
                <div className="relative flex items-center justify-between gap-2 px-3 py-2">
                  {!done && pct > 0 && (
                    <div
                      className="pointer-events-none absolute inset-y-0 left-0 bg-[var(--accent-soft)] transition-all"
                      style={{ width: `${pct}%` }}
                    />
                  )}
                  <div className="relative z-10 min-w-0 flex-1">
                    <div className="truncate text-[12.5px] font-medium text-[var(--text)]">
                      {d.fileName || d.url}
                    </div>
                    <div className="tabular text-[11px] text-[var(--muted)]">
                      {done ? (
                        <span className="text-[var(--ok)]">Tamamlandı · {fmtBytes(d.size || d.downloaded)}</span>
                      ) : (
                        <>
                          {fmtBytes(d.downloaded)}
                          {d.size ? ` / ${fmtBytes(d.size)}` : ""}
                          {d.speed ? ` · ${fmtSpeed(d.speed)}` : ""}
                        </>
                      )}
                    </div>
                  </div>

                  <div className="relative z-10 flex items-center gap-1 shrink-0">
                    {done ? (
                      <>
                        {filePath && (
                          <>
                            <button
                              onClick={() => {
                                if (shaOpen) {
                                  setShaTargetPath(null);
                                  bridge?.clearShaResult();
                                } else {
                                  setShaTargetPath(filePath);
                                  setShaExpected("");
                                  bridge?.verifyFileSha256(filePath, "");
                                }
                              }}
                              className="h-7 rounded-md border border-[var(--border)] bg-[var(--surface)] px-1.5 font-mono text-[10.5px] text-[var(--text-soft)] hover:border-[var(--accent)] cursor-pointer"
                              title="SHA-256 doğrulama"
                            >
                              SHA
                            </button>
                            <button
                              onClick={() => bridge?.revealPath(filePath)}
                              className="grid h-7 w-7 place-items-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                              title="Klasörde göster"
                            >
                              <FolderOpen className="h-3.5 w-3.5" />
                            </button>
                            <button
                              onClick={() => {
                                bridge?.sendDownloadToBench(filePath);
                                onSentToBench();
                              }}
                              className="inline-flex h-7 items-center gap-1 rounded-lg border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2 text-[11px] font-semibold text-[var(--accent)] cursor-pointer"
                            >
                              <span>Dönüştür</span>
                              <ArrowRight className="h-3 w-3" />
                            </button>
                          </>
                        )}
                      </>
                    ) : (
                      <>
                        <span className="font-mono text-[12px] font-bold tabular text-[var(--accent)] mr-0.5">
                          %{Math.round(pct)}
                        </span>
                        <button
                          onClick={() =>
                            bridge?.downloadAction(active ? "pause" : "resume", JSON.stringify([d.id]))
                          }
                          className="grid h-7 w-7 place-items-center rounded-md border border-[var(--border)] bg-[var(--surface)] text-[var(--text-soft)] cursor-pointer"
                          title={active ? "Duraklat" : "Devam et"}
                        >
                          {active ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                        </button>
                        <button
                          onClick={() => bridge?.downloadAction("remove", JSON.stringify([d.id]))}
                          className="grid h-7 w-7 place-items-center rounded-md text-[var(--muted)] hover:text-[var(--danger)] cursor-pointer"
                          title="Kaldır"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {shaOpen && filePath && (
                  <div className="border-t border-[var(--border)] bg-[var(--input)] px-3 py-2 flex flex-col gap-1.5 text-[11px]">
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 text-[var(--muted)]">
                        <ShieldCheck className="h-3 w-3 text-[var(--accent)]" />
                        SHA-256
                      </span>
                      {currentSha?.matched === true && (
                        <span className="font-semibold text-[var(--ok)]">Eşleşti ✓</span>
                      )}
                      {currentSha?.matched === false && (
                        <span className="font-semibold text-[var(--danger)]">Uyuşmadı</span>
                      )}
                    </div>
                    <div className="truncate font-mono text-[10.5px] text-[var(--text-soft)]">
                      {currentSha?.sha256 || "Hesaplanıyor…"}
                    </div>
                    <div className="flex gap-1.5">
                      <input
                        type="text"
                        value={shaExpected}
                        onChange={(e) => setShaExpected(e.target.value)}
                        placeholder="Beklenen SHA-256 yapıştır…"
                        className="flex-1 min-w-0 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2 py-1 font-mono text-[10.5px] text-[var(--text)] outline-none"
                      />
                      <button
                        onClick={() => bridge?.verifyFileSha256(filePath, shaExpected.trim())}
                        className="rounded-md bg-[var(--accent-soft)] border border-[var(--accent-border)] px-2 py-1 text-[10.5px] font-semibold text-[var(--accent)] cursor-pointer"
                      >
                        Doğrula
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
