import { FormEvent, useEffect, useRef, useState } from "react";
import { api, ApiError, Business, Offer, Sample } from "./api";
import { goTo } from "./App";
import { rememberNote } from "./Report";
import { StepHeader } from "./Steps";

/** S17: what she sells, one row per item, each with its own photo. The rows are sent to the Reader as the same
 *  "name - ₹price" lines a pasted list would be (no prompt change); each photo is attached to the item the Reader
 *  made from its row once the shop exists (the server matches her words: app/photos.py::match_item). */
type Row = {
  key: number;
  name: string;
  price: string;
  photo: File | null;
  preview: string | null;
  error: string;
};

const ACCEPT = "image/jpeg,image/png,image/webp";
const MAX_PHOTO_MB = 7; // app/photos.py MAX_UPLOAD_BYTES
const MAX_SHOP_PICS = 6; // app/photos.py MAX_SHOP_PHOTOS
let nextKey = 1;
const emptyRow = (name = "", price = ""): Row => ({
  key: nextKey++,
  name,
  price,
  photo: null,
  preview: null,
  error: "",
});

/** "650" -> "₹650"; anything else ("from 300", "₹1,200", "Rs 80") as she wrote it. */
export function priceText(price: string): string {
  const p = price.trim();
  return /^\d+(?:[.,]\d+)*$/.test(p) ? `₹${p}` : p;
}

/** The rows as a price list, one "name - price" line per filled row. */
export function rowsToList(rows: { name: string; price: string }[]): string {
  return rows
    .filter((r) => r.name.trim())
    .map((r) =>
      r.price.trim()
        ? `${r.name.trim()} - ${priceText(r.price)}`
        : r.name.trim(),
    )
    .join("\n");
}

/** A pasted list back into rows (for the examples): the price is after the last " - ". */
export function listToRows(list: string): { name: string; price: string }[] {
  return list
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => {
      const i = l.lastIndexOf(" - ");
      return i > 0
        ? { name: l.slice(0, i).trim(), price: l.slice(i + 3).trim() }
        : { name: l, price: "" };
    });
}

/** S24: Describe is five short parts instead of one long form. Nothing is sent until the last part. */
const PARTS = [
  { key: "idea", title: "Your idea" },
  { key: "offer", title: "What customers do" },
  { key: "items", title: "What you offer" },
  { key: "media", title: "Photos & videos" },
  { key: "check", title: "Check & make" },
] as const;
type PartKey = (typeof PARTS)[number]["key"];

const OFFERS: { key: Offer; title: string; text: string }[] = [
  { key: "items", title: "Buy things I make or sell", text: "Cakes, meals, candles, clothes, plants, books… They add to a basket and order." },
  { key: "services", title: "Book my time or a service", text: "Stitching, fittings, makeup, repairs, sessions… They request a day and time." },
  { key: "classes", title: "Join my classes or courses", text: "Yoga, dance, art, music, tuition… They pick a course or pass and a batch." },
];

const OFFER_LABELS: Record<Offer, string> = { items: "buy things", services: "book a service", classes: "join classes" };

/** What step 3 calls her list, and the example in its first row, from what she chose in step 2. */
function listWords(offers: Offer[]): { legend: string; hint: string; first: string; paste: string; more: string; name: string; sheet: string } {
  if (offers.length === 1 && offers[0] === "services")
    return { legend: "Your services and prices", hint: "One line per service: its name and price (a “from” price is fine).",
      first: "Blouse stitching", paste: "Blouse stitching - from ₹650\nAlterations - from ₹150", more: "+ Add another service", name: "Service name", sheet: "price list" };
  if (offers.length === 1 && offers[0] === "classes")
    return { legend: "Your classes, courses and passes", hint: "One line each: its name and price. Add what it includes in the name if you like.",
      first: "Drop-in class", paste: "Drop-in class - ₹450\n10-class pack - ₹3800\nBeginners' 4-week course - ₹2800", more: "+ Add another class", name: "Class, course or pass", sheet: "price list" };
  if (offers.length > 1)
    return { legend: "Everything you offer", hint: "Classes, services and things you sell: one line each, with the price. We sort them out.",
      first: "Item, service or class", paste: "Drop-in class - ₹450\nYoga mat - ₹1200", more: "+ Add another line", name: "Name", sheet: "price list" };
  return { legend: "What you sell", hint: "One line per item: its name (with the size, if it has one), the price, and a photo if you have one.",
    first: "Chocolate truffle cake 1/2 kg", paste: "Chocolate cake 1/2 kg - ₹650\nCupcakes box of 6 - ₹420", more: "+ Add another item", name: "Item name", sheet: "menu" };
}

/** A rough check before anything is sent (the server checks every link again). */
export function videoProblem(text: string): string {
  const lines = text.split("\n").map((l) => l.trim()).filter(Boolean);
  if (lines.length > 6) return "Please add at most 6 videos.";
  const ok = /^(https?:\/\/)?((www\.|m\.)?youtube\.com\/(watch\?|shorts\/|live\/)|youtu\.be\/|(www\.)?instagram\.com\/(reels?|p|tv)\/)\S+$/i;
  const bad = lines.find((l) => !ok.test(l));
  return bad ? `“${bad.slice(0, 60)}” isn't a YouTube or Instagram video link.` : "";
}

/** Her offers worked out from a saved shop (for "Read it again"). */
function offersOf(b: Business): Offer[] {
  const kinds = new Set((b.profile.products ?? []).filter((p) => !p.addon).map((p) => p.sold_as ?? ""));
  const out: Offer[] = [];
  if (kinds.has("")) out.push("items");
  if (kinds.has("service")) out.push("services");
  if (kinds.has("class")) out.push("classes");
  return out.length ? out : ["items"];
}

type ShopPic = { key: number; file: File; preview: string };

/** `businessId` (S17): back to Describe for a shop she already made. Her saved words come back; "Read it again"
 *  re-reads them for THIS shop (same address, no second shop), only before launch. */
export default function Describe({
  guest = false,
  businessId,
}: {
  guest?: boolean;
  businessId?: number;
}) {
  const again = businessId !== undefined;
  const [biz, setBiz] = useState<Business | null>(null);
  const [loadError, setLoadError] = useState<ApiError | null>(null);
  const [part, setPart] = useState<PartKey>("idea");
  const [seen, setSeen] = useState<Set<PartKey>>(() => new Set(["idea"]));
  const [description, setDescription] = useState("");
  const [offers, setOffers] = useState<Offer[]>([]);
  const [timings, setTimings] = useState(""); // class times (batches), asked only when she runs classes
  const [sellTimes, setSellTimes] = useState(""); // when she sells, asked only when customers buy things
  const [mode, setMode] = useState<"rows" | "paste">("rows");
  const [rows, setRows] = useState<Row[]>(() => [emptyRow(), emptyRow()]);
  const [priceList, setPriceList] = useState("");
  const [menuPhoto, setMenuPhoto] = useState<File | null>(null);
  const [shopPics, setShopPics] = useState<ShopPic[]>([]);
  const [videos, setVideos] = useState("");
  const [stepError, setStepError] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const [samples, setSamples] = useState<Sample[]>([]);
  const rowsRef = useRef(rows);
  rowsRef.current = rows;
  const picsRef = useRef(shopPics);
  picsRef.current = shopPics;
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (again) return;
    api
      .samples()
      .then(setSamples)
      .catch(() => setSamples([]));
  }, [again]);
  useEffect(() => {
    if (businessId === undefined) return;
    api
      .get(businessId)
      .then((b) => {
        setBiz(b);
        setDescription(b.description ?? "");
        const words = b.price_list ?? "";
        const parsed = listToRows(words).map((r) => emptyRow(r.name, r.price));
        setPriceList(words);
        if (parsed.length) setRows(parsed);
        else if (words.trim()) setMode("paste");
        setOffers(offersOf(b));
        setTimings((b.profile.batches ?? []).join("\n"));
        setSellTimes(b.profile.hours ?? "");
        setVideos(
          (b.profile.videos ?? [])
            .map((v) => (v.provider === "youtube" ? `https://youtu.be/${v.vid}` : `https://www.instagram.com/${v.vid}/`))
            .join("\n"),
        );
      })
      .catch((e) =>
        setLoadError(e instanceof ApiError ? e : new ApiError(String(e), 0)),
      );
  }, [businessId]);
  const launched =
    !!biz &&
    (biz.status === "live" ||
      biz.latest_plan?.status === "approved" ||
      biz.latest_plan?.status === "running");
  // Free the photo previews when she leaves the page.
  useEffect(
    () => () => {
      rowsRef.current.forEach((r) => r.preview && URL.revokeObjectURL(r.preview));
      picsRef.current.forEach((p) => URL.revokeObjectURL(p.preview));
    },
    [],
  );

  const update = (key: number, patch: Partial<Row>) =>
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  function pickPhoto(row: Row, f: File | null) {
    if (row.preview) URL.revokeObjectURL(row.preview);
    if (f && f.size > MAX_PHOTO_MB * 1024 * 1024) {
      update(row.key, {
        photo: null,
        preview: null,
        error: `That photo is too big. Please use one under ${MAX_PHOTO_MB} MB.`,
      });
      return;
    }
    update(row.key, {
      photo: f,
      preview: f ? URL.createObjectURL(f) : null,
      error: "",
    });
  }

  function removeRow(row: Row) {
    if (row.preview) URL.revokeObjectURL(row.preview);
    setRows((rs) =>
      rs.length > 1 ? rs.filter((r) => r.key !== row.key) : [emptyRow()],
    );
  }

  function addShopPic(f: File) {
    if (f.size > MAX_PHOTO_MB * 1024 * 1024) {
      setStepError(`That photo is too big. Please use one under ${MAX_PHOTO_MB} MB.`);
      return;
    }
    setStepError("");
    setShopPics((ps) => (ps.length >= MAX_SHOP_PICS ? ps : [...ps, { key: nextKey++, file: f, preview: URL.createObjectURL(f) }]));
  }

  const list = mode === "rows" ? rowsToList(rows) : priceList;
  const hasList = !!(list.trim() || (mode === "paste" && menuPhoto));
  const words = listWords(offers);
  const index = PARTS.findIndex((p) => p.key === part);

  /** Why she can't leave this part yet ("" = she can). */
  function blocker(k: PartKey): string {
    if (k === "idea" && !description.trim()) return "Tell us a little about your business first: a line or two is enough.";
    if (k === "offer" && !offers.length) return "Choose at least one: what will customers do on your page?";
    if (k === "items" && !hasList) return "Add at least one thing you offer, with its price (or a photo of your price list).";
    if (k === "media") return videoProblem(videos);
    return "";
  }

  function goPart(k: PartKey) {
    setStepError("");
    setPart(k);
    setSeen((s) => new Set([...s, k]));
    window.setTimeout(() => heading.current?.focus(), 0);
  }

  function next() {
    const why = blocker(part);
    if (why) {
      setStepError(why);
      return;
    }
    goPart(PARTS[index + 1].key);
  }

  /** A part she already reached can be opened from the progress row, as long as the parts before it are fine. */
  function canOpen(k: PartKey): boolean {
    const i = PARTS.findIndex((p) => p.key === k);
    return seen.has(k) && PARTS.slice(0, i).every((p) => !blocker(p.key));
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (part !== "check") return next(); // Enter in a field moves on; only the last part sends
    const bad = PARTS.find((p) => blocker(p.key));
    if (bad) {
      goPart(bad.key);
      setStepError(blocker(bad.key));
      return;
    }
    setBusy("Reading your business…");
    setError(null);
    try {
      const photo = mode === "paste" ? menuPhoto : null;
      const extra = {
        offers,
        timings: offers.includes("classes") ? timings : "",
        sellTimes: offers.includes("items") ? sellTimes : "",
        videos,
      };
      const b = again
        ? await api.reread(businessId, description, list, photo, extra)
        : await api.create(description, list, photo, extra);
      const notes: string[] = b.assistant_note ? [b.assistant_note] : [];
      const withPhotos =
        mode === "rows" ? rows.filter((r) => r.photo && r.name.trim()) : [];
      const missed: string[] = [];
      const total = withPhotos.length + shopPics.length;
      let n = 0;
      for (const r of withPhotos) {
        setBusy(`Adding your photos (${++n} of ${total})…`);
        try {
          await api.addItemPhoto(b.id, r.photo as File, r.name.trim());
        } catch {
          missed.push(`“${r.name.trim()}”`);
        }
      }
      let shopMissed = 0;
      for (const p of shopPics) {
        setBusy(`Adding your photos (${++n} of ${total})…`);
        try {
          await api.addPhoto(b.id, p.file);
        } catch {
          shopMissed++;
        }
      }
      if (missed.length)
        notes.push(
          `We couldn't add the photo for ${missed.join(", ")}. ` +
            "Add it below, next to the item: nothing else was lost.",
        );
      if (shopMissed)
        notes.push(`We couldn't add ${shopMissed} of your shop photos. Add them again under Photos below.`);
      if (notes.length) rememberNote(b.id, notes.join(" "));
      goTo(`#/b/${b.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError(String(err), 0));
    } finally {
      setBusy("");
    }
  }

  const toggleOffer = (k: Offer) =>
    setOffers((o) => (o.includes(k) ? o.filter((x) => x !== k) : OFFERS.map((x) => x.key).filter((x) => x === k || o.includes(x))));

  return (
    <>
      <StepHeader current="describe" businessId={businessId} />
      <p className="eyebrow">
        Step 1 of 5 · describe{guest ? " · practice" : ""}
      </p>
      <h1>Describe your business</h1>
      {loadError && <ErrorBox error={loadError} />}
      {again && launched && (
        <div className="status" role="note">
          <p>
            Your shop is already launched, so it can't be read again from
            scratch. Change its details on the{" "}
            <a href={`#/b/${businessId}`}>Review page</a> instead.
          </p>
        </div>
      )}
      {again && biz && !launched && (
        <p className="status" role="note">
          These are the words you gave us. Change anything, then{" "}
          <strong>Read it again</strong>: the details on the next page are
          replaced with the new reading, for this same shop and address.
          Anything it doesn't find (like your WhatsApp, UPI or delivery areas)
          stays as you set it.{" "}
          <a href={`#/b/${businessId}`}>Back to Review without changes</a>
        </p>
      )}
      {guest && (
        <p className="practice" role="note">
          Practice only, without an account: your shop can't go live and is
          deleted after 24 hours. <a href="#/signin?next=new">Sign in</a> to
          keep it and launch for real.
        </p>
      )}
      <p className="tagline">
        Tell us in your own words what you sell, where, and when you're open.
        Then add each thing you sell with its price and a photo. We'll turn it
        into your website — you can check and change everything next.
      </p>

      {(!again || (biz && !launched)) && (
        <form className="card describe-steps" onSubmit={submit} noValidate>
          <ol className="part-row" aria-label="Parts of this page">
            {PARTS.map((p, i) => (
              <li key={p.key} className={p.key === part ? "part-here" : seen.has(p.key) ? "part-done" : ""}>
                <button
                  type="button"
                  onClick={() => goPart(p.key)}
                  disabled={p.key === part || !canOpen(p.key)}
                  aria-current={p.key === part ? "step" : undefined}
                >
                  <span className="part-n">{i + 1}</span>
                  <span className="part-t">{p.title}</span>
                </button>
              </li>
            ))}
          </ol>
          <h2 className="part-h" tabIndex={-1} ref={heading}>
            <span className="muted small">Part {index + 1} of {PARTS.length} · </span>
            {PARTS[index].title}
          </h2>

          {part === "idea" && (
            <>
              <p className="muted">
                In your own words: what you do, where, when you're open, and how customers reach you today. No need to
                pick a category: we work out the rest.
              </p>
              {samples.length > 0 && (
                <p className="samples">
                  Try an example:{" "}
                  {samples.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      className="chip"
                      onClick={() => {
                        setDescription(s.description);
                        setPriceList(s.price_list);
                        setOffers(s.offers?.length ? s.offers : ["items"]);
                        rows.forEach((r) => r.preview && URL.revokeObjectURL(r.preview));
                        const parsed = listToRows(s.price_list).map((r) => emptyRow(r.name, r.price));
                        setRows(parsed.length ? parsed : [emptyRow()]);
                        setSeen(new Set(PARTS.map((p) => p.key)));
                        setStepError("");
                      }}
                    >
                      {s.owner_name}, {s.city}
                    </button>
                  ))}
                </p>
              )}
              <label className="field">
                <span>About your business</span>
                <textarea
                  rows={7}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="I make … / I teach … / I stitch … at home in (area, city). Customers reach me on Instagram and WhatsApp…"
                  maxLength={4000}
                />
              </label>
            </>
          )}

          {part === "offer" && (
            <>
              <fieldset className="field offer-cards">
                <legend>On your page, customers will…</legend>
                <small>Pick all that fit. A yoga studio might pick classes and things (mats, blocks).</small>
                <div className="offer-grid">
                  {OFFERS.map((o) => (
                    <label key={o.key} className={`offer-card${offers.includes(o.key) ? " on" : ""}`}>
                      <input type="checkbox" checked={offers.includes(o.key)} onChange={() => toggleOffer(o.key)} />
                      <strong>{o.title}</strong>
                      <span className="small muted">{o.text}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
              {/* only the question that fits what she ticked: class times for classes, selling days and times for
                  things; a service needs nothing more here (customers ask for a day and time, she confirms) */}
              {offers.includes("classes") && (
                <label className="field">
                  <span>
                    Your class or course times <span className="muted">(optional)</span>
                  </span>
                  <textarea
                    rows={3}
                    value={timings}
                    onChange={(e) => setTimings(e.target.value)}
                    placeholder={"Mon-Sat 6:30am\nMon-Sat 6:30pm\nTue & Thu 7am (beginners)"}
                    maxLength={600}
                  />
                  <small>One batch per line. Customers pick one when they join.</small>
                </label>
              )}
              {offers.includes("items") && (
                <label className="field">
                  <span>
                    When do you sell? Days and times <span className="muted">(optional)</span>
                  </span>
                  <input
                    value={sellTimes}
                    onChange={(e) => setSellTimes(e.target.value)}
                    placeholder="e.g. Mon-Sat, 10am to 8pm. Closed on Tuesdays."
                    maxLength={200}
                  />
                  <small>Shown on your page as your opening hours. You can change it later.</small>
                </label>
              )}
            </>
          )}

          {part === "items" &&
            (mode === "rows" ? (
              <fieldset className="field item-rows">
                <legend>{words.legend}</legend>
                <small>{words.hint}</small>
                <ol className="item-list">
                  {rows.map((r, i) => (
                    <li key={r.key} className="item-entry">
                      <div className="item-entry-fields">
                        <input
                          aria-label={`Item ${i + 1} name`}
                          value={r.name}
                          onChange={(e) => update(r.key, { name: e.target.value })}
                          placeholder={i === 0 ? words.first : words.name}
                          maxLength={120}
                        />
                        <input
                          aria-label={`Item ${i + 1} price`}
                          className="item-price"
                          value={r.price}
                          inputMode="decimal"
                          onChange={(e) => update(r.key, { price: e.target.value })}
                          placeholder="₹ price"
                          maxLength={40}
                        />
                      </div>
                      <div className="item-photo-row">
                        {r.preview && (
                          <img src={r.preview} alt="" width={56} height={56} className="item-thumb" />
                        )}
                        <PhotoButton
                          label={r.photo ? "Change photo" : "Add photo"}
                          inputLabel={`Photo of item ${i + 1}${r.name.trim() ? `: ${r.name.trim()}` : ""}`}
                          onPick={(f) => pickPhoto(r, f)}
                        />
                        {r.photo && (
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => pickPhoto(r, null)}>
                            Remove photo
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          aria-label={`Remove item ${i + 1}`}
                          onClick={() => removeRow(r)}
                        >
                          Remove item
                        </button>
                      </div>
                      {r.error && (
                        <p className="error small" role="alert">
                          {r.error}
                        </p>
                      )}
                    </li>
                  ))}
                </ol>
                <div className="actions">
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    onClick={() => setRows((rs) => [...rs, emptyRow()])}
                    disabled={rows.length >= 60}
                  >
                    {words.more}
                  </button>
                  <button
                    type="button"
                    className="link-like"
                    onClick={() => {
                      setPriceList(rowsToList(rows) || priceList);
                      setMode("paste");
                    }}
                  >
                    Paste a whole list instead
                  </button>
                </div>
              </fieldset>
            ) : (
              <>
                <label className="field">
                  <span>Price list</span>
                  <textarea
                    rows={6}
                    value={priceList}
                    onChange={(e) => setPriceList(e.target.value)}
                    placeholder={words.paste}
                    maxLength={4000}
                  />
                </label>
                <label className="field">
                  <span>Or a photo of your printed or handwritten {words.sheet} (optional)</span>
                  <input type="file" accept={ACCEPT} onChange={(e) => setMenuPhoto(e.target.files?.[0] ?? null)} />
                </label>
                <p className="small muted">
                  You can add a photo of each one on the next page.{" "}
                  <button
                    type="button"
                    className="link-like"
                    onClick={() => {
                      const parsed = listToRows(priceList).map((r) => emptyRow(r.name, r.price));
                      if (parsed.length) setRows(parsed);
                      setMode("rows");
                    }}
                  >
                    Add items one by one, with photos
                  </button>
                </p>
              </>
            ))}

          {part === "media" && (
            <>
              <p className="muted">
                Optional, and you can add or change these later. Photos of your work go at the top of your page; videos get
                their own section.
              </p>
              <fieldset className="field">
                <legend>Photos of your shop, studio or work</legend>
                <small>Up to {MAX_SHOP_PICS}. The first one is the big picture at the top of your page.</small>
                {shopPics.length > 0 && (
                  <ul className="shop-pics">
                    {shopPics.map((p, i) => (
                      <li key={p.key}>
                        <img src={p.preview} alt="" width={96} height={96} />
                        <button
                          type="button"
                          className="btn btn-ghost btn-sm"
                          aria-label={`Remove shop photo ${i + 1}`}
                          onClick={() => {
                            URL.revokeObjectURL(p.preview);
                            setShopPics((ps) => ps.filter((x) => x.key !== p.key));
                          }}
                        >
                          Remove
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {shopPics.length < MAX_SHOP_PICS && (
                  <PhotoButton label="+ Add a photo" inputLabel="Add a shop photo" onPick={addShopPic} />
                )}
              </fieldset>
              <label className="field">
                <span>
                  Video links <span className="muted">(optional)</span>
                </span>
                <textarea
                  rows={3}
                  value={videos}
                  onChange={(e) => setVideos(e.target.value)}
                  placeholder={"https://youtu.be/…\nhttps://www.instagram.com/reel/…"}
                  maxLength={2000}
                />
                <small>
                  One YouTube or Instagram link per line, up to 6: a class, how you make things, a happy customer. Nothing
                  loads from YouTube until a visitor presses play.
                </small>
              </label>
            </>
          )}

          {part === "check" && (
            <>
              <p className="muted">Here's what we'll read. You can check and change everything on the next page.</p>
              <dl className="describe-summary">
                <div>
                  <dt>Your words</dt>
                  <dd>{description.trim().length > 220 ? description.trim().slice(0, 220) + "…" : description.trim()}</dd>
                </div>
                <div>
                  <dt>Customers will</dt>
                  <dd>{offers.map((o) => OFFER_LABELS[o]).join(", ") || "-"}</dd>
                </div>
                {offers.includes("classes") && timings.trim() && (
                  <div>
                    <dt>Class times</dt>
                    <dd>{timings.trim().split("\n").filter(Boolean).join("; ")}</dd>
                  </div>
                )}
                {offers.includes("items") && sellTimes.trim() && (
                  <div>
                    <dt>When you sell</dt>
                    <dd>{sellTimes.trim()}</dd>
                  </div>
                )}
                <div>
                  <dt>{words.legend}</dt>
                  <dd>
                    {mode === "rows"
                      ? `${rows.filter((r) => r.name.trim()).length} listed` +
                        (rows.some((r) => r.photo) ? `, ${rows.filter((r) => r.photo).length} with a photo` : "")
                      : menuPhoto && !priceList.trim()
                        ? "From your price list photo"
                        : `${priceList.split("\n").filter((l) => l.trim()).length} lines`}
                  </dd>
                </div>
                <div>
                  <dt>Photos & videos</dt>
                  <dd>
                    {shopPics.length} photo{shopPics.length === 1 ? "" : "s"},{" "}
                    {videos.split("\n").filter((l) => l.trim()).length} video
                    {videos.split("\n").filter((l) => l.trim()).length === 1 ? "" : "s"}
                  </dd>
                </div>
              </dl>
            </>
          )}

          {stepError && (
            <p className="error" role="alert">
              {stepError}
            </p>
          )}
          {error && <ErrorBox error={error} />}
          <div className="actions part-actions">
            {index > 0 && (
              <button type="button" className="btn btn-ghost" onClick={() => goPart(PARTS[index - 1].key)} disabled={!!busy}>
                Back
              </button>
            )}
            {part === "check" ? (
              // distinct keys: React must not reuse the "Next" button, or the click that opens this part also sends the form
              <button key="make" className="btn btn-primary" type="submit" disabled={!!busy}>
                {busy || (again ? "Read it again" : "Make my website")}
              </button>
            ) : (
              <button key={`next-${part}`} className="btn btn-primary" type="button" onClick={next}>
                Next: {PARTS[index + 1].title}
              </button>
            )}
          </div>
        </form>
      )}

      {!again && (
        <p className="muted">
          Already made one?{" "}
          <a href="#/shops">
            {guest ? "See your practice shops" : "See your shops"}
          </a>
          .
        </p>
      )}
    </>
  );
}

function PhotoButton({
  label,
  inputLabel,
  onPick,
}: {
  label: string;
  inputLabel: string;
  onPick: (f: File) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className="btn btn-ghost btn-sm"
        onClick={() => ref.current?.click()}
      >
        {label}
      </button>
      <input
        ref={ref}
        type="file"
        accept={ACCEPT}
        hidden
        aria-label={inputLabel}
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) onPick(f);
        }}
      />
    </>
  );
}

export function ErrorBox({ error }: { error: ApiError }) {
  return (
    <div className="status status-error" role="alert">
      <p>{error.message}</p>
      {error.status === 404 && (
        <p>
          <a href="#/shops">Back to My shops</a>
        </p>
      )}
      {error.details !== null && typeof error.details !== "string" && (
        <details>
          <summary>Details</summary>
          <pre>{JSON.stringify(error.details, null, 2)}</pre>
        </details>
      )}
    </div>
  );
}
