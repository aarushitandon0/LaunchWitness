import { useEffect, useState } from "react";
import { api, ApiError, Business, DesignSuggestion, Look, ThemeInfo } from "./api";
import { CustomDesignCard } from "./CustomDesign";

/** A small picture of a theme: its colours, its hero layout and its corner radius, drawn with the seller's own name. */
function Thumb({ t, accent, name }: { t: ThemeInfo; accent: string; name: string }) {
  const a = t.accents.find((x) => x.key === accent) ?? t.accents[0];
  const r = Math.min(parseInt(t.tokens.radius, 10) || 12, 22);
  const centred = t.hero === "centered";
  return (
    <svg viewBox="0 0 160 110" aria-hidden="true" focusable="false" className="theme-thumb">
      <rect width="160" height="110" fill={t.tokens.bg} />
      <rect x="10" y="7" width="140" height="14" rx="7" fill={t.tokens.paper} stroke={t.tokens.line} />
      <circle cx="19" cy="14" r="4" fill={a.color} />
      <text x="27" y="17" fontSize="6" fontWeight="700" fill={t.tokens.ink}>
        {name.slice(0, 22)}
      </text>
      <rect x="126" y="10" width="20" height="8" rx="4" fill={a.color} />
      {centred ? (
        <>
          <rect x="34" y="30" width="92" height="9" rx="2" fill={t.tokens.ink} />
          <rect x="52" y="43" width="56" height="4" rx="2" fill={t.tokens.ink2} opacity=".5" />
          {[0, 1, 2].map((i) => (
            <rect key={i} x={18 + i * 46} y={56 + (i === 1 ? 4 : 0)} width="40" height="48" rx="18" fill={t.tokens.soft} />
          ))}
        </>
      ) : t.hero === "cover" ? (
        <>
          {/* S23: a full-width photo with the words low on it */}
          <rect x="0" y="26" width="160" height="84" fill={t.tokens.soft} />
          <circle cx="118" cy="58" r="16" fill={a.color} opacity=".35" />
          <rect x="14" y="70" width="70" height="9" rx="2" fill={t.tokens.ink} />
          <rect x="14" y="83" width="44" height="4" rx="2" fill={t.tokens.ink2} opacity=".6" />
          <rect x="14" y="92" width="30" height="10" rx="5" fill={a.color} />
        </>
      ) : t.hero === "editorial" ? (
        <>
          <rect x="14" y="30" width="132" height="11" rx="1" fill={t.tokens.ink} />
          <rect x="14" y="46" width="132" height="1" fill={t.tokens.ink} />
          <rect x="14" y="54" width="46" height="4" rx="2" fill={t.tokens.ink2} opacity=".6" />
          <rect x="14" y="62" width="30" height="10" rx="1" fill={a.color} />
          <rect x="70" y="54" width="76" height="48" rx="2" fill={t.tokens.soft} />
        </>
      ) : (
        <>
          {t.hero === "board" && <rect x="8" y="26" width="144" height="78" rx="6" fill={t.tokens.soft} stroke={t.tokens.ink} strokeWidth="2" />}
          <rect x="16" y="34" width="62" height="8" rx="2" fill={t.tokens.ink} />
          <rect x="16" y="46" width="48" height="8" rx="2" fill={t.tokens.ink} />
          <rect x="16" y="60" width="52" height="3" rx="1.5" fill={t.tokens.ink2} opacity=".5" />
          <rect x="16" y="70" width="30" height="10" rx="5" fill={a.color} />
          {t.hero === "arch" || t.hero === "frame" ? (
            <path d={t.hero === "arch" ? "M92 100V58a24 24 0 0 1 48 0v42Z" : "M92 100V56c0-10 12-16 24-24 12 8 24 14 24 24v44Z"}
              fill={t.tokens.soft} stroke={t.hero === "frame" ? a.color : "none"} />
          ) : t.hero === "collage" ? (
            <>
              <path d="M88 100V50a15 15 0 0 1 30 0v50Z" fill={t.tokens.soft} />
              <rect x="122" y="34" width="24" height="31" rx="5" fill={a.tint} />
              <rect x="122" y="69" width="24" height="31" rx="5" fill={t.tokens.soft} />
            </>
          ) : (
            <>
              <rect x="88" y="34" width="56" height="56" rx={r / 2} fill={t.tokens.soft} />
              <circle cx="116" cy="62" r="12" fill={a.tint} stroke={a.color} strokeWidth="1.5" />
            </>
          )}
          {t.hero === "ledger" && <rect x="92" y="38" width="48" height="48" rx="3" fill="none" stroke={a.color} strokeDasharray="3 2" />}
        </>
      )}
    </svg>
  );
}

/**
 * The look of the shop. Choosing saves at once (and is logged), then the private preview below reloads. Only keys
 * from the fixed lists are sent: the server refuses anything else.
 */
export function ThemePicker({
  biz,
  onSaved,
  onHeadline,
}: {
  biz: Business;
  onSaved: (b: Business) => void;
  onHeadline?: (headline: string) => void; // S23: puts a headline idea into her own form (she saves it like any edit)
}) {
  const [list, setList] = useState<ThemeInfo[]>([]);
  const [design, setDesign] = useState<DesignSuggestion | null>(null);
  const [designing, setDesigning] = useState(false);
  const [note, setNote] = useState("");
  const [html, setHtml] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [look, setLook] = useState<Look>(""); // S23b: "custom" = her custom design before she uses it; S25: "site" = her new page
  const id = biz.id;
  const current = biz.theme;

  const loadPreview = (l: Look = "") => {
    setLook(l);
    return api.preview(id, "home", true, l).then(setHtml).catch(() => setHtml(null));
  };
  useEffect(() => {
    api.themes().then(setList).catch(() => setList([]));
    loadPreview();
  }, [id]);
  const custom = !!current.custom_on || !!current.site_on; // a look picked by hand is "on" only without either

  async function choose(theme: string, accent: string) {
    setBusy(true);
    setError("");
    try {
      const b = await api.setTheme(id, theme, accent);
      onSaved(b);
      await loadPreview();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't change the look. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function sign(motif: string, art: string) {
    setBusy(true);
    setError("");
    try {
      const b = await api.setSignature(id, motif, art);
      onSaved(b);
      await loadPreview();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't change that. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  // S23: Claude suggests (nothing is saved); she accepts with one press. Keys only; checked again by the server.
  async function askDesign() {
    setDesigning(true);
    setError("");
    setNote("");
    try {
      setDesign(await api.suggestDesign(id));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't make a design right now. Please try again.");
    } finally {
      setDesigning(false);
    }
  }

  async function saveDesign(
    d: { theme: string; accent: string; motif: string; art: string; order: string; keep_custom?: boolean },
    done: string,
  ) {
    setBusy(true);
    setError("");
    try {
      const b = await api.applyDesign(id, d);
      onSaved(b);
      setNote(done);
      await loadPreview();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't change that. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  if (!list.length) return null;
  const active = list.find((t) => t.key === current.key) ?? list[0];
  return (
    <section className="card theme-card" aria-labelledby="theme-h">
      <h3 id="theme-h">The look of your shop</h3>
      <p className="muted small">
        We suggested <strong>{list.find((t) => t.key === current.suggested)?.label}</strong>
        {current.chosen ? "" : " (not saved yet)"}. Pick another and your shop changes at once. Your prices, photos and
        order form stay exactly the same.
      </p>
      <CustomDesignCard
        biz={biz}
        busy={busy}
        setBusy={setBusy}
        onSaved={(b, done) => {
          onSaved(b);
          setNote(done);
          loadPreview();
        }}
        onHeadline={
          onHeadline &&
          ((h) => {
            onHeadline(h);
            setNote("Headline added to “Big headline” below. Press “Save changes” to keep it.");
          })
        }
        onPreview={(l) => loadPreview(l)}
        onStandard={(d) => setDesign(d)}
        other={
          <button type="button" className="btn btn-line" onClick={askDesign} disabled={designing || busy}>
            {designing ? "Choosing…" : design ? "Pick another of our looks" : "Pick one of our looks"}
          </button>
        }
      />
      {design && (
        <div className="design-card" role="region" aria-label="Suggested design">
          {design.reason && <p className="design-why">{design.reason}</p>}
          <ul className="design-keys">
            <li><span>Look</span><b>{design.labels.theme}</b></li>
            <li><span>Colour</span><b>{design.labels.accent}</b></li>
            <li><span>Drawings</span><b>{design.labels.motif}, {design.labels.art.toLowerCase()}</b></li>
            <li><span>Page order</span><b>{design.labels.order}</b></li>
          </ul>
          <div className="design-actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy}
              onClick={() =>
                saveDesign(
                  { theme: design.theme, accent: design.accent, motif: design.motif, art: design.art, order: design.order },
                  "Done: your shop now uses this design. Look at the preview below.",
                ).then(() => setDesign(null))
              }
            >
              Use this design
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setDesign(null)}>
              Not now
            </button>
          </div>
          {design.headlines.length > 0 && onHeadline && (
            <>
              <p className="muted small">Headline ideas, from your own words:</p>
              <ul className="headline-ideas">
                {design.headlines.map((h) => (
                  <li key={h}>
                    <span>“{h}”</span>
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      onClick={() => {
                        onHeadline(h);
                        setNote("Headline added to “Big headline” below. Press “Save changes” to keep it.");
                      }}
                    >
                      Use this headline
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          {design.source !== "claude" && (
            <p className="muted small">
              {design.source === "rules"
                ? "Made from your own words by our simple rules (our assistant isn't available for this shop right now)."
                : "Our assistant is resting for today, so this is a sample idea."}
            </p>
          )}
        </div>
      )}
      {note && (
        <p className="ok small" role="status">
          {note}
        </p>
      )}
      <div className="theme-grid" role="radiogroup" aria-label="Shop look">
        {list.map((t) => (
          <div className="theme-item" key={t.key}>
            <button
              type="button"
              role="radio"
              aria-checked={!custom && t.key === current.key}
              aria-label={`${t.label}. ${t.blurb}`}
              className={"theme-opt" + (!custom && t.key === current.key ? " on" : "")}
              disabled={busy}
              onClick={() => choose(t.key, t.key === current.key ? current.accent : "")}
            >
              {/* S23: a real picture of this look (one of our demo shops); the sketch when there is none */}
              {t.example ? (
                <img className="theme-shot" src={t.example.thumb} width={960} height={600} loading="lazy" decoding="async" alt="" />
              ) : (
                <Thumb t={t} accent={t.key === current.key ? current.accent : ""} name={biz.name} />
              )}
              <strong>{t.label}</strong>
              <small>{t.blurb}</small>
            </button>
            {t.example && (
              <a className="theme-example small" href={t.example.url} target="_blank" rel="noopener noreferrer">
                See an example shop ↗
              </a>
            )}
          </div>
        ))}
      </div>
      <div className="accent-row" role="radiogroup" aria-label="Accent colour">
        <span className="muted small">Colour:</span>
        {active.accents.map((a) => (
          <button
            type="button"
            key={a.key}
            role="radio"
            aria-checked={!custom && a.key === current.accent}
            className={"accent-opt" + (!custom && a.key === current.accent ? " on" : "")}
            disabled={busy}
            onClick={() => choose(active.key, a.key)}
          >
            <span className="swatch" style={{ background: a.color }} aria-hidden="true" />
            {a.label}
          </button>
        ))}
      </div>
      <p className="muted small" style={{ marginTop: 12 }}>
        Your shop's own touch: the little drawings in the top of your page. We picked these from your shop's name; choose
        another any time.
      </p>
      <div className="sig-row" role="radiogroup" aria-label="Drawings">
        {current.motifs.map((m) => (
          <button
            type="button"
            key={m.key}
            role="radio"
            aria-checked={m.key === current.motif}
            aria-label={m.label}
            className={"sig-opt" + (m.key === current.motif ? " on" : "")}
            disabled={busy}
            onClick={() => sign(m.key, "")}
          >
            <span dangerouslySetInnerHTML={{ __html: m.svg }} />
            <small>{m.label}</small>
          </button>
        ))}
      </div>
      <div className="sig-row" role="radiogroup" aria-label="Where the drawings sit">
        {current.arts.map((a) => (
          <button
            type="button"
            key={a.key}
            role="radio"
            aria-checked={a.key === current.art}
            aria-label={a.label}
            className={"sig-opt" + (a.key === current.art ? " on" : "")}
            disabled={busy}
            onClick={() => sign("", a.key)}
          >
            <span dangerouslySetInnerHTML={{ __html: a.svg }} />
            <small>{a.label}</small>
          </button>
        ))}
      </div>
      {/* S25: on a new page made by Claude, the sections sit where that page puts them */}
      {!current.site_on && (<>
      <p className="muted small" style={{ marginTop: 12 }}>
        What comes first after your menu:
      </p>
      <div className="accent-row" role="radiogroup" aria-label="Page order">
        {current.orders
          .filter((o) => o.key !== "reviews_first" || biz.profile.testimonials.length > 0)
          .map((o) => (
            <button
              type="button"
              key={o.key || "default"}
              role="radio"
              aria-checked={o.key === current.section_order}
              className={"accent-opt" + (o.key === current.section_order ? " on" : "")}
              disabled={busy}
              onClick={() =>
                saveDesign(
                  { theme: current.key, accent: current.accent, motif: current.motif, art: current.art, order: o.key, keep_custom: true },
                  "Page order saved.",
                )
              }
            >
              {o.label}
            </button>
          ))}
      </div>
      </>)}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {html !== null && (
        <>
          <p className="muted small">
            {look === "site"
              ? "Preview of the new page made for you. Nothing has changed on your shop yet."
              : look === "custom"
              ? "Preview of the design made for you. Nothing has changed on your shop yet."
              : "Private preview of your last saved shop. Only you can see this."}
          </p>
          {/* Same locked-down frame as the full-screen preview: opaque origin, no forms, no top navigation. */}
          <iframe className="theme-preview" title="Live preview of your shop's look" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" srcDoc={html} />
        </>
      )}
    </section>
  );
}
