import { useEffect, useState } from "react";

const STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
const LABELS = {
  PLACED: "Order placed",
  ACCEPTED: "Restaurant accepted",
  PREPARING: "Being prepared",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export default function Tracker({ orderId }) {
  const [order, setOrder] = useState(null);

  useEffect(() => {
    const source = new EventSource(`/api/orders/${orderId}/events`);
    source.addEventListener("status", (event) =>
      setOrder(JSON.parse(event.data)),
    );
    source.addEventListener("end", () => source.close()); // stops the browser reconnecting
    return () => source.close();
  }, [orderId]);

  if (!order) return null;
  const current = STEPS.indexOf(order.status);
  const arrives = new Date(order.arrives_at).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <section className="card tracker">
      <h3>Your order</h3>
      <p className="muted">
        {order.restaurant_name} · ₹{order.total}
        {order.status !== "CANCELLED" &&
          order.status !== "DELIVERED" &&
          ` · arriving about ${arrives}`}
      </p>
      {order.status === "CANCELLED" ? (
        <p className="warn">This order was cancelled.</p>
      ) : (
        <ol className="steps">
          {STEPS.map((step, i) => (
            <li
              key={step}
              className={i < current ? "done" : i === current ? "current" : ""}
            >
              {LABELS[step]}
            </li>
          ))}
        </ol>
      )}
      <p className="hint">Demo speed: time runs 10× faster.</p>
    </section>
  );
}
