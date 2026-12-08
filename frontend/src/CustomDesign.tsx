import { useState, type ReactNode } from "react";
import { api, ApiError, Business, CustomDesign, DesignSuggestion } from "./api";

/** S23b: a small picture of a checked custom design: its six colours, drawn with the shop's own name. */
function Mini({ d, name }: { d: CustomDesign; name: string }) {
  const p = d.spec.palette;
  const r = { none: 0, small: 6, medium: 12, large: 20 }[d.spec.radius] ?? 12;
  return (
    <div className="custom-mini" aria-hidden="true" style={{ background: p.background, color: p.text, borderRadius: r }}>
      <b style={{ color: p.text }}>{name}</b>
      <span style={{ color: p.muted }}>{d.labels.heading_font} · {d.labels.body_font}</span>
      <span className="custom-mini-card" style={{ background: p.surface, borderRadius: r / 2 }}>
        <i style={{ background: p.accent, color: p.accent_text, borderRadius: r / 2 }}>Order</i>
      </span>
      <span className="custom-swatches">
        {Object.values(p).map((c, i) => (
          <i key={i} style={{ background: c }} />
        ))}
      </span>
    </div>
  );
}

/**
 * "Designed for you by Claude" (S23b). The card shows only a design the server checked (colours readable, every key
 * from a fixed list). She previews it before using it; "Another version" is limited per day; a standard look is one
 * press away. When no custom design could be made she is told plainly that a standard design was suggested instead.
 */
export function CustomDesignCard({
  biz,
  busy,
  setBusy,
  onSaved,
  onHeadline,
  onPreview,
  onStandard,
  other,
}: {
  biz: Business;
  busy: boolean;
  setBusy: (b: boolean) => void;
  onSaved: (b: Business, note: string) => void;
  onHeadline?: (h: string) => void;
  onPreview: (look: "" | "custom") => void;
  onStandard: (d: DesignSuggestion) => void;
  other: ReactNode; // the second way: Claude picks one of our looks (ThemePicker's "Design my shop" suggestion)
}) {
  const saved = biz.theme.custom ?? null;
  const on = !!biz.theme.custom_on;
  const [card, setCard] = useState<CustomDesign | null>(saved);
  const [making, setMaking] = useState(false);
  const [message, setMessage] = useState("");
  const [left, setLeft] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [previewing, setPreviewing] = useState(false);

  async function make() {
    setMaking(true);
    setError("");
    setMessage("");
    try {
      const out = await api.makeCustomDesign(biz.id);
      setLeft(out.left);
      if (out.ok) {
        setCard(out);
        setPreviewing(true);
        onPreview("custom");
      } else {
        setMessage(out.message);
        onStandard(out.standard);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't make a design right now. Please try again.");
    } finally {
      setMaking(false);
    }
  }

  async function use() {
    setBusy(true);
    setError("");
    try {
      const b = await api.applyCustomDesign(biz.id);
      setPreviewing(false);
      onSaved(b, "Done: your shop now uses the design made for you. To go back, pick any look below.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "We couldn't change that. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="design-help custom-help">
      <div>
        <strong>Let Claude design it</strong>
        <p className="muted small">
          Claude can make a design just for your shop (your own colours, fonts and top of the page; we check every colour
          is easy to read), or pick the best of our looks below. Your words, menu, order form and basket stay the same,
          and nothing changes until you say so.
        </p>
      </div>
      <div className="design-buttons">
        <button type="button" className="btn btn-accent" onClick={make} disabled={making || busy || left === 0}>
          {making ? "Designing…" : card ? "Another version" : "Design it for me"}
        </button>
        {other}
      </div>
      {left !== null && (
        <p className="muted small" role="status">
          {left === 0 ? "That's all the versions for today. Try again tomorrow." : `${left} more version${left === 1 ? "" : "s"} today.`}
        </p>
      )}
      {message && (
        <p className="small" role="status">
          {message}
        </p>
      )}
      {card && (
        <div className={"design-card custom-card" + (on ? " on" : "")} role="region" aria-label="Designed for you by Claude">
          <Mini d={card} name={biz.name} />
          {card.reason && <p className="design-why">{card.reason}</p>}
          <ul className="design-keys">
            <li><span>Top of the page</span><b>{card.labels.hero}</b></li>
            <li><span>Fonts</span><b>{card.labels.heading_font} and {card.labels.body_font}</b></li>
            <li><span>Cards and corners</span><b>{card.labels.cards}, {card.labels.radius.toLowerCase()}</b></li>
            <li><span>Spacing</span><b>{card.labels.spacing}</b></li>
            <li><span>Page order</span><b>{card.labels.order}</b></li>
          </ul>
          <div className="design-actions">
            {on ? (
              <p className="ok small">Your shop uses this design now.</p>
            ) : (
              <>
                <button type="button" className="btn btn-primary" disabled={busy} onClick={use}>
                  Use this design
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    setPreviewing(!previewing);
                    onPreview(previewing ? "" : "custom");
                  }}
                >
                  {previewing ? "Show my shop as it is" : "Preview it"}
                </button>
              </>
            )}
          </div>
          {card.headlines.length > 0 && onHeadline && (
            <>
              <p className="muted small">Headline ideas, from your own words:</p>
              <ul className="headline-ideas">
                {card.headlines.map((h) => (
                  <li key={h}>
                    <span>“{h}”</span>
                    <button type="button" className="btn btn-ghost btn-sm" onClick={() => onHeadline(h)}>
                      Use this headline
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
