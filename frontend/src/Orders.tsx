import { useEffect, useState } from "react";
import { api, ApiError, Business, inr, Order, OrderStatus } from "./api";
import { ErrorBox } from "./Describe";
import { SoldOutToday } from "./SoldOut";

const LABEL: Record<OrderStatus, string> = {
  new: "New",
  confirmed: "Confirmed",
  paid: "Paid",
  done: "Done",
  cancelled: "Cancelled",
};
const ACTION: Record<OrderStatus, string> = {
  new: "",
  confirmed: "Mark confirmed",
  paid: "Mark paid",
  done: "Mark done",
  cancelled: "Cancel order",
};

const when = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });

/** A shop's orders, newest first, for its owner (test orders are left out by the server). Mobile-first. */
// S13: the order's email goes through the outbox; this is its real state (the order itself is always saved)
const EMAIL_WORDS: Record<string, string> = {
  sent: "sent",
  queued: "sending",
  retrying: "retrying (our email is slow right now; your order is safe here)",
  failed: "failed: we couldn't email this order to you, but it's saved here",
  pending: "not recorded",
};

/** S24: how an order is handed over, in her words ("visit" = she goes to the customer's home). */
const WHERE_LABEL: Record<Exclude<Order["fulfilment"], "">, string> = {
  pickup: "Pickup",
  delivery: "Delivery",
  visit: "Home visit",
};

/** S24: a booking request (a service booked or a class joined) rather than things to hand over. */
function isBooking(o: Order) {
  return o.items.some((it) => it.sold_as);
}

export function OrdersPage({ businessId }: { businessId: number }) {
  const [biz, setBiz] = useState<Business | null>(null);
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<number | null>(null);
  const [rowError, setRowError] = useState<{ id: number; message: string } | null>(null);

  useEffect(() => {
    api.get(businessId).then(setBiz).catch(setError);
    api.orders(businessId).then(setOrders).catch(setError);
  }, [businessId]);

  const move = async (o: Order, to: OrderStatus) => {
    if (to === "cancelled" && !window.confirm(`Cancel order ${o.ref}? This can't be undone.`)) return;
    setBusy(o.id);
    setRowError(null);
    try {
      const updated = await api.setOrderStatus(businessId, o.id, to);
      setOrders((list) => (list ?? []).map((x) => (x.id === o.id ? updated : x)));
    } catch (e) {
      setRowError({ id: o.id, message: e instanceof ApiError ? e.message : "That didn't work. Please try again." });
    } finally {
      setBusy(null);
    }
  };

  if (error) return <ErrorBox error={error} />;
  if (!orders || !biz) return <p>Loading…</p>;
  const fresh = orders.filter((o) => o.status === "new").length;
  return (
    <>
      <p className="eyebrow">
        <a href="#/shops">My shops</a> · {biz.name}
      </p>
      <h1>Orders</h1>
      <p className="tagline">
        {orders.length === 0
          ? "No orders yet. When a customer orders on your shop, it appears here and in your email."
          : `${orders.length} order${orders.length === 1 ? "" : "s"}${fresh ? `, ${fresh} new` : ""}. Newest first.`}
      </p>
      <SoldOutToday biz={biz} onChange={setBiz} compact />
      <p className="muted small">
        “Message on WhatsApp” opens your own WhatsApp with a message ready to send to the customer. We never send
        anything for you, and customers don't see these statuses.
      </p>
      <ul className="order-list">
        {orders.map((o) => (
          <li key={o.id} className={`order-card order-${o.status}`}>
            <div className="order-top">
              <strong>{o.customer_name}</strong>
              <span className={`order-status s-${o.status}`}>{LABEL[o.status]}</span>
            </div>
            <div className="muted small">
              {o.ref} · {when(o.created_at)}
            </div>
            <ul className="order-items">
              {o.items.length ? (
                o.items.map((it, i) => (
                  <li key={i}>
                    <span>
                      {it.qty} × {[it.name, it.option_label, it.choice].filter(Boolean).join(" · ")}
                      {it.custom_note && (
                        <span className="order-wish" data-testid="custom-note">
                          <br />
                          <strong>What they want:</strong> {it.custom_note}
                        </span>
                      )}
                    </span>
                    <span>{inr(it.qty * it.price_inr)}</span>
                  </li>
                ))
              ) : (
                <li>
                  <span>No items chosen, see the note</span>
                </li>
              )}
              {o.fee_inr > 0 && (
                <li>
                  <span>{o.fulfilment === "delivery" ? "Delivery / shipping" : "Charge"}</span>
                  <span>{inr(o.fee_inr)}</span>
                </li>
              )}
              <li className="order-total">
                <span>Total</span>
                <span>{inr(o.total_inr)}</span>
              </li>
            </ul>
            {o.fulfilment && (
              <div className="order-where">
                <strong>{WHERE_LABEL[o.fulfilment]}</strong>
                {o.wanted_date && <> · {o.fulfilment === "visit" ? "preferred date" : "wanted by"} {o.wanted_date}</>}
                {o.time_slot && <> · {o.time_slot}</>}
                {(o.fulfilment === "delivery" || o.fulfilment === "visit") && (
                  <address style={{ fontStyle: "normal", whiteSpace: "pre-line" }}>
                    {o.delivery_address}
                    {"\n"}PIN {o.delivery_pin}
                  </address>
                )}
              </div>
            )}
            {!o.fulfilment && isBooking(o) && (
              <p className="order-where">
                <strong>Booking request</strong>
                {o.wanted_date && <> · preferred date {o.wanted_date}</>}
                {o.time_slot && <> · {o.time_slot}</>}
              </p>
            )}
            {!o.fulfilment && !isBooking(o) && o.wanted_date && <p className="order-where">Wanted by {o.wanted_date}</p>}
            {o.has_ref_photo && (
              <div className="order-photo" data-testid="ref-photo">
                <strong>Reference photo</strong>
                <a href={`/api/businesses/${businessId}/orders/${o.id}/reference-photo`} target="_blank" rel="noopener noreferrer">
                  <img
                    src={`/api/businesses/${businessId}/orders/${o.id}/reference-photo`}
                    alt={`Reference photo from ${o.customer_name}`}
                    loading="lazy"
                    style={{ display: "block", maxWidth: "min(100%, 280px)", maxHeight: 280, borderRadius: 8, marginTop: 6 }}
                  />
                </a>
              </div>
            )}
            {o.payment_label && <p className="order-pay">{o.payment_label}</p>}
            {o.payment_claim && (
              <div className="order-claim" data-testid="payment-claim">
                <p>
                  <strong>{o.payment_claim.says}</strong>
                  {o.payment_claim.has_screenshot && (
                    <>
                      {" · "}
                      <a
                        href={`/api/businesses/${businessId}/orders/${o.id}/payment-screenshot`}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        View screenshot
                      </a>
                    </>
                  )}
                </p>
                {(o.status === "new" || o.status === "confirmed") && (
                  <p className="muted">
                    This is what your customer typed. LaunchWitness can't see your bank. Check your UPI app, then mark
                    the order Paid.
                  </p>
                )}
              </div>
            )}
            {o.note && <p className="order-note">“{o.note}”</p>}
            <p className="order-phone">{o.tel_url ? <a href={o.tel_url}>{o.customer_phone}</a> : o.customer_phone}</p>
            <p className={`order-email ${o.email_status === "failed" ? "warn" : "muted"}`}>
              Email to you: {EMAIL_WORDS[o.email_status] ?? o.email_status}
            </p>
            <div className="order-actions">
              {o.whatsapp_url && (
                <a className="btn btn-wa btn-sm" href={o.whatsapp_url} target="_blank" rel="noopener noreferrer">
                  Message on WhatsApp
                </a>
              )}
              {o.next_statuses.map((to) => (
                <button
                  key={to}
                  type="button"
                  className={to === "cancelled" ? "btn btn-ghost btn-sm" : "btn btn-primary btn-sm"}
                  disabled={busy === o.id}
                  onClick={() => move(o, to)}
                >
                  {to === "paid" ? o.paid_action : ACTION[to]}
                </button>
              ))}
            </div>
            {rowError?.id === o.id && (
              <p className="error" role="alert">
                {rowError.message}
              </p>
            )}
          </li>
        ))}
      </ul>
    </>
  );
}
