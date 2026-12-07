/** S21: the demo shops on the landing strip. Same names and order as DEMOS in backend/app/sites/demo.py (a backend
 * test checks the slugs, names, looks and that each thumbnail exists and is small). Thumbnails are made by
 * scripts/make_demo_thumbs.js from the real demo pages. */
export type DemoShop = { slug: string; name: string; look: string; thumb: string };

export const DEMO_SHOPS: DemoShop[] = [
  { slug: "meera", name: "Meera's Eggless Bakes", look: "Bakery", thumb: "/demos/meera.webp" },
  { slug: "sugarcrumb", name: "Sugar & Crumb Cake Studio", look: "Patisserie", thumb: "/demos/sugarcrumb.webp" },
  { slug: "ember", name: "Ember & Clay Candles", look: "Candles", thumb: "/demos/ember.webp" },
  { slug: "prana", name: "Prana Yoga Studio", look: "Yoga", thumb: "/demos/prana.webp" },
  { slug: "zari", name: "Zari & Thread Tailoring", look: "Boutique", thumb: "/demos/zari.webp" },
  { slug: "greencorner", name: "Green Corner Nursery", look: "Plants", thumb: "/demos/greencorner.webp" },
  { slug: "sunita", name: "Annapurna Ghar Ka Khana", look: "Home kitchen", thumb: "/demos/sunita.webp" },
  { slug: "giftgarden", name: "Gift Garden Hampers", look: "Gifts", thumb: "/demos/giftgarden.webp" },
  { slug: "mitti", name: "Kala Mitti Ceramics", look: "Handmade", thumb: "/demos/mitti.webp" },
  { slug: "imran", name: "Sheikh Ladies & Gents Tailors", look: "Tailoring", thumb: "/demos/imran.webp" },
  { slug: "chapter", name: "Second Chapter Books", look: "General", thumb: "/demos/chapter.webp" },
];

/** Phone thumbnail size (the files are 390 x 780, the first screen of each demo on a phone). */
export const THUMB_W = 390;
export const THUMB_H = 780;

/** S21B: laptop thumbnail (the first screen of each demo in a 1440 x 900 window, saved at 960 x 600, 16:10).
 * Same name with "-laptop"; shown only at >= LAPTOP_MIN px wide (a <picture> source, so a phone never downloads it). */
export const LAPTOP_W = 960;
export const LAPTOP_H = 600;
export const LAPTOP_MIN = 1024;
export const laptopThumb = (d: DemoShop) => d.thumb.replace(/\.webp$/, "-laptop.webp");

/** S24: the demo gallery page (#/demos) groups the demos by what a customer does there. The page's kind must match what
 * the backend draws (offering.primary of each demo: "" = order, "service" = book, "class" = join); a backend test checks. */
export type DemoKind = "order" | "book" | "join";
export const DEMO_GROUPS: { id: string; title: string; text: string; kind: DemoKind; slugs: string[] }[] = [
  {
    id: "food",
    title: "Home food & bakes",
    text: "Customers add cakes, meals and treats to a basket and order ahead, for pickup or delivery.",
    kind: "order",
    slugs: ["meera", "sugarcrumb", "sunita"],
  },
  {
    id: "goods",
    title: "Handmade goods, gifts & more",
    text: "A shop of things she makes or sells: candles, pottery, plants, hampers, books. Pickup, delivery or shipping.",
    kind: "order",
    slugs: ["ember", "mitti", "greencorner", "giftgarden", "chapter"],
  },
  {
    id: "bookings",
    title: "Tailors & boutiques",
    text: "Customers request a booking: what they need stitched, a preferred day and time, and a photo of the design.",
    kind: "book",
    slugs: ["zari", "imran"],
  },
  {
    id: "classes",
    title: "Classes & studios",
    text: "Customers pick a class, course or pass, choose a batch and send a request. Videos of the classes on the page.",
    kind: "join",
    slugs: ["prana"],
  },
];

export const KIND_WORDS: Record<DemoKind, string> = {
  order: "Add to basket and order",
  book: "Request a booking",
  join: "Pick a batch and join",
};
