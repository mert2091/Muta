import { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Check,
  Clipboard,
  Copy,
  Download,
  FolderOpen,
  Image as ImageIcon,
  Loader2,
  Play,
  Search,
} from "lucide-react";
import { Button } from "./ui/primitives";
import { tr } from "../i18n";
import { cn } from "../lib/utils";
import type { AppSettingsDTO, QtBridge, WebProbeDTO } from "../types";

type DownloadMode = "photos" | "video" | "audio" | "thumbnail";

const ALL_MODES: DownloadMode[] = ["photos", "video", "audio", "thumbnail"];

function detectClientPlatform(url: string): { id: string; label: string; defaultMode: DownloadMode } | null {
  const low = url.trim().toLowerCase();
  if (!low.startsWith("http://") && !low.startsWith("https://")) return null;
  try {
    const u = new URL(url.trim());
    const h = u.hostname.toLowerCase();
    const p = u.pathname.toLowerCase();
    if (h.includes("instagram.com") || h.includes("instagr.am")) {
      const isReel = p.includes("/reel/") || p.includes("/reels/") || p.includes("/tv/");
      return { id: "instagram", label: "Instagram", defaultMode: isReel ? "video" : "photos" };
    }
    if (h.includes("tiktok.com")) {
      return { id: "tiktok", label: "TikTok", defaultMode: p.includes("/photo/") ? "photos" : "video" };
    }
    if (h.includes("youtube.com") || h.includes("youtu.be")) {
      return { id: "youtube", label: "YouTube", defaultMode: "video" };
    }
    if (h === "x.com" || h.endsWith(".x.com") || h.includes("twitter.com") || h.includes("fxtwitter") || h.includes("vxtwitter")) {
      return { id: "twitter", label: "X / Twitter", defaultMode: "photos" };
    }
    if (h.includes("pinterest.") || h.includes("pin.it")) {
      return { id: "pinterest", label: "Pinterest", defaultMode: "photos" };
    }
    if (h.includes("reddit.com") || h.includes("redd.it")) {
      return { id: "reddit", label: "Reddit", defaultMode: "photos" };
    }
    if (/\.(jpg|jpeg|png|webp|avif|gif|heic|bmp|tiff)(\?|$)/.test(low)) {
      return { id: "image", label: "Görsel URL", defaultMode: "photos" };
    }
    return { id: "web", label: "Web Medyası", defaultMode: "video" };
  } catch {
    return null;
  }
}

function parseSelectionSpecClient(spec: string, maxId: number): number[] {
  if (maxId <= 0) return [];
  const raw = spec.trim().toLowerCase();
  if (!raw || raw === "hiçbiri" || raw === "hicbiri" || raw === "none" || raw === "0") return [];
  if (raw === "hepsi" || raw === "tümü" || raw === "tumu" || raw === "all" || raw === "*") {
    return Array.from({ length: maxId }, (_, i) => i + 1);
  }
  const chosen = new Set<number>();
  for (const part of raw.split(/[,;\s]+/)) {
    const token = part.trim();
    if (!token) continue;
    const rangeMatch = /^(\d+)\s*-\s*(\d+)$/.exec(token);
    if (rangeMatch) {
      const a = Number(rangeMatch[1]);
      const b = Number(rangeMatch[2]);
      const lo = Math.max(1, Math.min(a, b));
      const hi = Math.min(maxId, Math.max(a, b));
      for (let i = lo; i <= hi; i++) chosen.add(i);
      continue;
    }
    if (/^\d+$/.test(token)) {
      const v = Number(token);
      if (v >= 1 && v <= maxId) chosen.add(v);
    }
  }
  return Array.from(chosen).sort((a, b) => a - b);
}

function formatIdsSpec(ids: number[], total: number): string {
  if (ids.length === 0) return "";
  if (total > 0 && ids.length === total) return "hepsi";
  return ids.join(", ");
}

function fmtDuration(sec?: number): string {
  if (!sec || sec <= 0) return "";
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function WebDownloadPanel({
  bridge,
  settings,
  probe,
}: {
  bridge: QtBridge | null;
  settings: AppSettingsDTO;
  probe: WebProbeDTO;
}) {
  const t = tr(settings.language);
  const isEn = settings.language === "en";
  const [url, setUrl] = useState(probe.url || "");
  const [mode, setMode] = useState<DownloadMode>("photos");
  const [maxHeight, setMaxHeight] = useState<number>(0);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [quickInput, setQuickInput] = useState<string>("");
  const [lastProbeSeq, setLastProbeSeq] = useState<number>(0);

  useEffect(() => {
    if (probe.url && probe.url !== url && url === "") {
      setUrl(probe.url);
    }
  }, [probe.url]);

  useEffect(() => {
    const seq = probe.probeSeq || 0;
    if (seq > 0 && seq !== lastProbeSeq) {
      setLastProbeSeq(seq);
      const modes = probe.availableModes && probe.availableModes.length > 0 ? probe.availableModes : ALL_MODES;
      const preferred = probe.suggestedMode && modes.includes(probe.suggestedMode) ? probe.suggestedMode : modes[0];
      setMode(preferred);
      if (probe.qualityOptions && probe.qualityOptions.length > 0) {
        setMaxHeight(probe.qualityOptions[0].height);
      } else if (probe.availableHeights && probe.availableHeights.length > 0) {
        setMaxHeight(probe.availableHeights[0]);
      } else {
        setMaxHeight(0);
      }
      if (probe.items && probe.items.length > 0) {
        const allIds = probe.items.map((it) => it.id);
        setSelectedIds(allIds);
        setQuickInput(formatIdsSpec(allIds, allIds.length));
      } else {
        setSelectedIds([]);
        setQuickInput("");
      }
    }
  }, [probe.probeSeq]);

  const detectedClient = useMemo(() => detectClientPlatform(url), [url]);

  const handleUrlInput = (nextUrl: string, autoProbe = false) => {
    setUrl(nextUrl);
    setSelectedIds([]);
    setQuickInput("");
    const cli = detectClientPlatform(nextUrl);
    if (cli) {
      setMode(cli.defaultMode);
      if (autoProbe) {
        bridge?.probeWebUrl(nextUrl);
      }
    }
  };

  const doPaste = () => {
    bridge?.pasteWebLink((pasted) => {
      if (pasted) {
        handleUrlInput(pasted, true);
      }
    });
  };

  const probeMatchesUrl = !probe.loading && (probe.probeSeq || 0) > 0 && probe.url.trim() === url.trim();
  const hasError = !probe.loading && Boolean(probe.errorTitle || probe.errorMessage);
  const availableModes: DownloadMode[] =
    probeMatchesUrl && probe.availableModes && probe.availableModes.length > 0
      ? probe.availableModes
      : ALL_MODES;

  const qualityOptions = useMemo(() => {
    if (probeMatchesUrl && probe.qualityOptions && probe.qualityOptions.length > 0) {
      return probe.qualityOptions;
    }
    const rawH =
      probeMatchesUrl && probe.availableHeights && probe.availableHeights.length > 0
        ? probe.availableHeights
        : [1080, 720, 480];
    return Array.from(new Set(rawH))
      .sort((a, b) => b - a)
      .map((h) => ({
        height: h,
        label: h >= 4320 ? `8K (${h}p)` : h >= 2160 ? `4K (${h}p)` : h >= 1440 ? `2K (${h}p)` : `${h}p`,
        sizeMb: null as number | null,
        codec: "",
      }));
  }, [probeMatchesUrl, probe.qualityOptions, probe.availableHeights]);

  const carouselItems = useMemo(() => {
    if (!probeMatchesUrl || !probe.items || probe.items.length === 0) return [];
    return probe.items;
  }, [probeMatchesUrl, probe.items]);

  const toggleItem = (id: number) => {
    setSelectedIds((prev) => {
      const next = prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].sort((a, b) => a - b);
      setQuickInput(formatIdsSpec(next, carouselItems.length));
      return next;
    });
  };

  const handleQuickInputChange = (val: string) => {
    setQuickInput(val);
    if (carouselItems.length > 0) {
      const parsed = parseSelectionSpecClient(val, carouselItems.length);
      setSelectedIds(parsed);
    }
  };

  const selectAllItems = () => {
    const all = carouselItems.map((it) => it.id);
    setSelectedIds(all);
    setQuickInput(formatIdsSpec(all, all.length));
  };

  const selectNoneItems = () => {
    setSelectedIds([]);
    setQuickInput("");
  };

  const updateCookieBrowser = (browser: string) => {
    bridge?.saveSettings(JSON.stringify({ ...settings, web_cookies_browser: browser }));
  };

  const platformBadge = probeMatchesUrl && probe.platformLabel ? probe.platformLabel : detectedClient?.label;

  const ctaLabel = useMemo(() => {
    if (mode === "photos") {
      if (carouselItems.length > 1) {
        const count = selectedIds.length;
        return isEn ? `Download ${count} Photos` : `${count} Fotoğrafı İndir`;
      }
      return isEn ? "Download Photo" : "Fotoğrafı İndir";
    }
    if (mode === "audio") {
      return isEn ? "Download Audio · MP3" : "Sesi İndir · MP3";
    }
    if (mode === "thumbnail") {
      return isEn ? "Download Thumbnail" : "Kapağı İndir";
    }
    const qLabel = maxHeight > 0 ? `${maxHeight}p` : isEn ? "Best" : "En İyi";
    return isEn ? `Download Video · ${qLabel}` : `Videoyu İndir · ${qLabel}`;
  }, [mode, carouselItems.length, selectedIds.length, maxHeight, isEn]);

  const modeCards: { id: DownloadMode; title: string; sub: string }[] = [
    { id: "photos", title: isEn ? "Photo" : "Fotoğraf", sub: t.modePhotosSub },
    { id: "video", title: "Video", sub: t.modeVideoSub },
    { id: "audio", title: isEn ? "Audio" : "Ses", sub: t.modeAudioSub },
    { id: "thumbnail", title: isEn ? "Cover" : "Kapak", sub: t.modeThumbSub },
  ];

  const disableDownload =
    !url.trim() ||
    probe.loading ||
    (mode === "photos" && carouselItems.length > 1 && selectedIds.length === 0);

  return (
    <div className="flex h-full flex-col gap-2.5 overflow-hidden">
      {/* URL Input & Meta Card */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 flex flex-col gap-2.5 shrink-0">
        <div className="flex items-center gap-2">
          <div className="h-9 flex-1 rounded-lg border border-[var(--border-strong)] bg-[var(--input)] px-2.5 flex items-center gap-2 focus-within:border-[var(--accent)]">
            {platformBadge && (
              <span className="rounded-md border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2 py-0.5 text-[10.5px] font-bold text-[var(--accent)] shrink-0">
                {platformBadge}
              </span>
            )}
            <input
              value={url}
              onChange={(e) => handleUrlInput(e.target.value, false)}
              onPaste={(e) => {
                const pasted = e.clipboardData.getData("text").trim();
                if (pasted.startsWith("http://") || pasted.startsWith("https://")) {
                  setTimeout(() => handleUrlInput(pasted, true), 20);
                }
              }}
              placeholder={t.urlPlaceholder}
              className="flex-1 bg-transparent text-[12.5px] text-[var(--text)] placeholder:text-[var(--muted)] focus:outline-none min-w-0"
            />
          </div>
          <Button size="sm" variant="subtle" className="h-9 px-3 shrink-0" onClick={doPaste}>
            <Clipboard className="h-3.5 w-3.5" strokeWidth={1.6} />
            {t.paste}
          </Button>
          <Button
            size="sm"
            variant="subtle"
            className="h-9 px-3 shrink-0"
            onClick={() => bridge?.probeWebUrl(url)}
            disabled={probe.loading || !url.trim()}
          >
            {probe.loading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Search className="h-3.5 w-3.5" strokeWidth={1.6} />
            )}
            {probe.loading ? t.probingBtn : t.probeBtn}
          </Button>
        </div>

        {/* Meta Strip after probe */}
        {probeMatchesUrl && !hasError && (
          <div className="flex items-center justify-between gap-2 pt-0.5">
            <div className="min-w-0 flex-1">
              <div className="truncate text-[12.5px] font-semibold text-[var(--text)]">
                {probe.uploader || probe.title || platformBadge}
              </div>
              <div className="truncate text-[11px] text-[var(--muted)]">
                {probe.title || probe.text}
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              {(probe.photoCount || 0) > 0 && (
                <span className="rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-0.5 text-[10.5px] text-[var(--text-soft)]">
                  {probe.photoCount} {isEn ? "photos" : "fotoğraf"}
                </span>
              )}
              {probe.durationSec ? (
                <span className="rounded-full border border-[var(--border)] bg-[var(--surface-2)] px-2.5 py-0.5 font-mono text-[10.5px] text-[var(--text-soft)]">
                  {fmtDuration(probe.durationSec)}
                </span>
              ) : null}
            </div>
          </div>
        )}
      </div>

      {/* Actionable Error & Recovery Card */}
      {hasError ? (
        <div className="flex-1 overflow-y-auto flex flex-col gap-2.5 pr-0.5">
          <div className="rounded-xl border border-red-400/35 bg-red-500/[0.07] p-3.5 flex flex-col gap-3">
            <div className="flex items-start gap-2.5">
              <div className="h-7 w-7 rounded-lg bg-red-500/15 text-red-400 grid place-items-center shrink-0 mt-0.5">
                <AlertCircle className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-[13px] font-semibold text-[var(--text)]">
                  {probe.errorTitle || (isEn ? "Could not download media" : "Medya indirilemedi")}
                </div>
                <div className="text-[11.5px] text-[var(--text-soft)] mt-1 leading-relaxed">
                  {probe.errorMessage || probe.text}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="coral"
                onClick={() => bridge?.probeWebUrlWithCookies(url, "none")}
              >
                {t.retryChrome}
              </Button>
              <Button
                size="sm"
                variant="subtle"
                onClick={() => bridge?.probeWebUrlWithCookies(url, "firefox")}
              >
                {t.retryEdge}
              </Button>
              {probe.rawError && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => bridge?.copyText(probe.rawError || probe.errorMessage || "")}
                >
                  <Copy className="h-3 w-3" />
                  {t.copyErrorDetail}
                </Button>
              )}
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* 4-Mode Segmented Strip */}
          <div className="grid grid-cols-4 gap-1.5 shrink-0">
            {modeCards.map((mc) => {
              const available = availableModes.includes(mc.id);
              const active = mode === mc.id;
              return (
                <button
                  key={mc.id}
                  onClick={() => available && setMode(mc.id)}
                  disabled={!available}
                  className={cn(
                    "h-10 rounded-lg border flex flex-col items-center justify-center leading-tight transition-colors cursor-pointer",
                    active
                      ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)] font-semibold"
                      : "border-[var(--border)] bg-[var(--input)] text-[var(--muted)] hover:text-[var(--text)]",
                    !available && "opacity-35 cursor-not-allowed"
                  )}
                >
                  <span className="text-[12px]">{mc.title}</span>
                  <span className="text-[9.5px] opacity-75">{mc.sub}</span>
                </button>
              );
            })}
          </div>

          {/* Main Mode Body */}
          {mode === "photos" && carouselItems.length > 1 ? (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 flex flex-col gap-2 min-h-0 flex-1">
              <div className="flex items-center justify-between gap-2 shrink-0">
                <div className="text-[12.5px] font-semibold text-[var(--text)]">
                  {t.carouselTitle}{" "}
                  <span className="text-[var(--accent)]">
                    {selectedIds.length} / {carouselItems.length} {isEn ? "selected" : "seçili"}
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={selectAllItems}
                    className="h-7 rounded-md border border-[var(--border-strong)] bg-[var(--surface-2)] px-2.5 text-[11px] font-medium text-[var(--text-soft)] hover:text-white cursor-pointer"
                  >
                    {t.selectAll}
                  </button>
                  <button
                    onClick={selectNoneItems}
                    className="h-7 rounded-md border border-[var(--border)] bg-[var(--input)] px-2.5 text-[11px] font-medium text-[var(--muted)] hover:text-white cursor-pointer"
                  >
                    {t.selectNone}
                  </button>
                </div>
              </div>

              {/* 4-column visual thumbnail grid */}
              <div className="flex-1 overflow-y-auto grid grid-cols-4 gap-2 pr-0.5 content-start">
                {carouselItems.map((it) => {
                  const selected = selectedIds.includes(it.id);
                  const previewSrc = it.thumbDataUrl || it.thumbUrl || "";
                  return (
                    <button
                      key={it.id}
                      type="button"
                      onClick={() => toggleItem(it.id)}
                      className={cn(
                        "relative h-[108px] rounded-lg overflow-hidden border-2 transition-all cursor-pointer group text-left",
                        selected
                          ? "border-[var(--accent)] shadow-[0_0_0_1px_var(--accent-soft)]"
                          : "border-transparent opacity-60 hover:opacity-90"
                      )}
                    >
                      {previewSrc ? (
                        <img
                          src={previewSrc}
                          alt={it.label}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="h-full w-full bg-gradient-to-br from-[#1b2a44] via-[#2b223d] to-[#3a2026] grid place-items-center">
                          <ImageIcon className="h-5 w-5 text-white/45" />
                        </div>
                      )}
                      <span
                        className={cn(
                          "absolute top-1.5 left-1.5 min-w-[22px] h-5 px-1.5 rounded-md text-[10.5px] font-bold grid place-items-center",
                          selected
                            ? "bg-[var(--accent)] text-[#120a06]"
                            : "bg-black/65 text-white"
                        )}
                      >
                        {it.id}
                      </span>
                      <span
                        className={cn(
                          "absolute top-1.5 right-1.5 h-5 w-5 rounded-md border grid place-items-center",
                          selected
                            ? "bg-[var(--accent)] border-[var(--accent)] text-[#120a06]"
                            : "bg-black/40 border-white/70"
                        )}
                      >
                        {selected && <Check className="h-3.5 w-3.5" strokeWidth={3} />}
                      </span>
                      {it.kind === "video" && (
                        <span className="absolute bottom-1.5 left-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[9.5px] font-semibold text-white flex items-center gap-1">
                          <Play className="h-2.5 w-2.5 fill-current" />
                          {fmtDuration(it.durationSec) || "Video"}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>

              {/* Quick number selection input */}
              <div className="shrink-0 flex flex-col gap-1 pt-1">
                <div className="flex items-center gap-2">
                  <span className="text-[11.5px] text-[var(--muted)] shrink-0">{t.quickNumLabel}</span>
                  <input
                    value={quickInput}
                    onChange={(e) => handleQuickInputChange(e.target.value)}
                    placeholder={t.quickNumPlaceholder}
                    className="h-7 flex-1 rounded-md border border-[var(--accent-border)] bg-[var(--input)] px-2.5 font-mono text-[12px] text-[var(--text)] focus:outline-none"
                  />
                </div>
                <div className="text-[10.5px] text-[var(--muted)]">{t.quickNumHint}</div>
              </div>
            </div>
          ) : mode === "video" ? (
            <div className="flex-1 overflow-y-auto flex flex-col gap-2 pr-0.5">
              {probeMatchesUrl && probe.thumbnailUrl && (
                <div className="relative h-[116px] rounded-xl overflow-hidden border border-[var(--border)] bg-black/40 shrink-0">
                  <img
                    src={probe.thumbnailUrl}
                    alt={probe.title || "Video"}
                    className="h-full w-full object-cover opacity-85"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />
                  <div className="absolute inset-0 grid place-items-center">
                    <div className="h-10 w-10 rounded-full bg-black/60 border border-white/20 grid place-items-center text-white">
                      <Play className="h-4 w-4 fill-current ml-0.5" />
                    </div>
                  </div>
                  {probe.durationSec ? (
                    <span className="absolute right-2 bottom-2 rounded bg-black/75 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-white">
                      {fmtDuration(probe.durationSec)}
                    </span>
                  ) : null}
                </div>
              )}

              <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3 flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-semibold text-[var(--text)]">
                    {t.qualityListTitle}{" "}
                    <span className="text-[var(--accent)] font-normal text-[11px]">
                      ({isEn ? "detected" : "bu videoda olanlar"})
                    </span>
                  </span>
                  <select
                    value={settings.web_cookies_browser || "none"}
                    onChange={(e) => updateCookieBrowser(e.target.value)}
                    className="h-6 rounded-md border border-[var(--border-strong)] bg-[var(--input)] px-2 text-[10.5px] text-[var(--text-soft)]"
                  >
                    <option value="none">{t.cookiesNone}</option>
                    <option value="chrome">Chrome</option>
                    <option value="edge">Microsoft Edge</option>
                    <option value="brave">Brave</option>
                    <option value="firefox">Firefox</option>
                  </select>
                </div>

                <div className="flex flex-col gap-1.5">
                  {qualityOptions.map((q) => {
                    const active = maxHeight === q.height;
                    return (
                      <button
                        key={q.height}
                        type="button"
                        onClick={() => setMaxHeight(q.height)}
                        className={cn(
                          "h-9 rounded-lg border px-3 flex items-center justify-between text-[12px] transition-colors cursor-pointer",
                          active
                            ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)] font-semibold"
                            : "border-[var(--border)] bg-[var(--input)] text-[var(--text-soft)] hover:text-white"
                        )}
                      >
                        <span className="flex items-center gap-2.5">
                          <span
                            className={cn(
                              "h-3.5 w-3.5 rounded-full border",
                              active
                                ? "border-[var(--accent)] bg-[var(--accent)] shadow-[inset_0_0_0_3px_var(--bg)]"
                                : "border-[var(--border-strong)]"
                            )}
                          />
                          {q.label}
                        </span>
                        <span className="flex items-center gap-2 font-mono text-[10.5px] text-[var(--muted)]">
                          {q.sizeMb ? `≈ ${q.sizeMb} MB` : ""}
                          {q.codec ? <span>{q.codec}</span> : null}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <div className="text-[10.5px] text-[var(--muted)]">{t.qualityRealOnlyHint}</div>
              </div>
            </div>
          ) : (
            <div className="flex-1 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3.5 flex flex-col justify-between gap-3">
              <div className="flex items-start gap-2.5 text-[12px] text-[var(--text-soft)]">
                <ImageIcon className="h-4 w-4 shrink-0 text-[var(--accent)] mt-0.5" />
                <span>{t.photosHint}</span>
              </div>
              <div className="flex items-center justify-between gap-3 pt-2 border-t border-[var(--border)]">
                <span className="text-[11.5px] text-[var(--muted)]">{t.cookiesLabel}</span>
                <select
                  value={settings.web_cookies_browser || "none"}
                  onChange={(e) => updateCookieBrowser(e.target.value)}
                  className="h-7 rounded-md border border-[var(--border-strong)] bg-[var(--input)] px-2 text-[11.5px] text-[var(--text)]"
                >
                  <option value="none">{t.cookiesNone}</option>
                  <option value="chrome">Chrome</option>
                  <option value="edge">Microsoft Edge</option>
                  <option value="brave">Brave</option>
                  <option value="firefox">Firefox</option>
                </select>
              </div>
            </div>
          )}

          {/* Footer Action Bar */}
          <div className="shrink-0 flex items-center justify-between gap-2.5 pt-0.5">
            <div className="min-w-0 flex-1 flex items-center gap-2">
              <div className="min-w-0 flex-1">
                <div className="text-[10px] text-[var(--muted)]">{t.saveFolder}</div>
                <div className="truncate font-mono text-[11px] text-[var(--text-soft)]">
                  {settings.web_download_dir}
                </div>
              </div>
              <Button size="sm" variant="subtle" onClick={() => bridge?.chooseWebDir()}>
                <FolderOpen className="h-3.5 w-3.5" strokeWidth={1.6} />
                {t.changeBtn}
              </Button>
            </div>
            <Button
              variant="coral"
              className="h-10 px-4 text-[13px] font-bold shrink-0"
              disabled={disableDownload}
              onClick={() => bridge?.downloadWeb(url, mode, maxHeight, JSON.stringify(selectedIds))}
            >
              <Download className="h-4 w-4" strokeWidth={2} />
              {ctaLabel}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
