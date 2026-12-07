import { DEMO_GROUPS, DEMO_SHOPS, KIND_WORDS, LAPTOP_H, LAPTOP_MIN, LAPTOP_W, laptopThumb, THUMB_H, THUMB_W } from "./landing/demoShops";

/** S24: every demo shop on one page, grouped by what a customer does there (order / book / join a class). Each card opens
 * the demo shop (same tab: the demo's banner links back here). Orders and bookings on demo shops are never real. */
export default function DemoGallery() {
  const bySlug = new Map(DEMO_SHOPS.map((d) => [d.slug, d]));
  return (
    <div className="demo-gallery">
      <p className="eyebrow">Demo shops</p>
      <h1>See what LaunchWitness makes</h1>
      <p className="tagline">
        Eleven made-up shops, each built from a few lines and a price list. Every kind of business gets the page it
        needs: a basket for a bakery, a booking request for a tailor, batches and videos for a yoga studio. Open any of
        them and try it: nothing you send there is real.
      </p>
      <nav className="gallery-jump" aria-label="Jump to a kind of shop">
        {DEMO_GROUPS.map((g) => (
          <a key={g.id} className="chip" href={`#/demos`} onClick={(e) => {
            e.preventDefault();
            document.getElementById(`demos-${g.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
          }}>
            {g.title}
          </a>
        ))}
      </nav>
      {DEMO_GROUPS.map((g) => (
        <section key={g.id} className="gallery-group" id={`demos-${g.id}`} aria-labelledby={`demos-${g.id}-h`}>
          <div className="gallery-head">
            <h2 id={`demos-${g.id}-h`}>{g.title}</h2>
            <span className={`kind-pill kind-${g.kind}`}>{KIND_WORDS[g.kind]}</span>
          </div>
          <p className="muted">{g.text}</p>
          <ul className="gallery-grid">
            {g.slugs.map((slug) => {
              const d = bySlug.get(slug);
              if (!d) return null;
              return (
                <li key={slug}>
                  <a className="gallery-card" href={`/demo/${slug}`}>
                    <picture>
                      <source media={`(min-width: ${LAPTOP_MIN}px)`} srcSet={laptopThumb(d)} width={LAPTOP_W} height={LAPTOP_H} />
                      <img src={d.thumb} width={THUMB_W} height={THUMB_H} alt="" loading="lazy" decoding="async" />
                    </picture>
                    <span className="gallery-meta">
                      <strong>{d.name}</strong>
                      <span className="small muted">{d.look} look · {KIND_WORDS[g.kind]}</span>
                      <span className="gallery-open">Open the demo shop →</span>
                    </span>
                  </a>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      <div className="actions">
        <a className="btn btn-primary" href="#/new">
          Make yours
        </a>
        <a className="btn btn-ghost" href="#/try">
          Try it without an account
        </a>
      </div>
    </div>
  );
}
