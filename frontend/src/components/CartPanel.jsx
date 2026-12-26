import DishImage from "./DishImage.jsx";

const PROBLEMS = {
  ALLERGEN_BLOCKED: "Contains one of your allergens",
  DIET_BLOCKED: "Doesn't fit your diet",
  RESTAURANT_CLOSED: "Restaurant is closed now",
  OUT_OF_DELIVERY_AREA: "Doesn't deliver to you",
};

export default function CartPanel({ cart }) {
  if (!cart || cart.lines.length === 0) {
    return (
      <section className="card cart">
        <h3>Your cart</h3>
        <p className="muted">Empty for now. Ask Genie for something tasty.</p>
      </section>
    );
  }

  return (
    <section className="card cart">
      <h3>Your cart</h3>
      <p className="muted">
        {cart.restaurant.name} · {cart.restaurant.cuisine}
      </p>
      <ul className="lines">
        {cart.lines.map((line) => (
          <li
            key={line.dish.id}
            className={line.problems.length ? "line problem" : "line"}
          >
            <DishImage
              name={line.dish.name}
              cuisine={cart.restaurant.cuisine}
            />
            <div className="line-info">
              <span>
                <span
                  className={`mark ${line.dish.veg_type}`}
                  title={line.dish.veg_type}
                />
                <strong>{line.dish.name}</strong>
              </span>
              <span className="muted">
                ₹{line.dish.price} × {line.quantity}
              </span>
              {line.problems.map((p) => (
                <span key={p} className="warn">
                  {PROBLEMS[p] || p}
                </span>
              ))}
            </div>
            <span className="price">₹{line.line_total}</span>
          </li>
        ))}
      </ul>
      {cart.problems.map((p) => (
        <p key={p} className="warn">
          {PROBLEMS[p] || p}
        </p>
      ))}
      <div className="bill">
        <span>Total</span>
        <strong>₹{cart.subtotal}</strong>
      </div>
      {cart.eta_minutes && (
        <p className="muted">Arrives in about {cart.eta_minutes} min</p>
      )}
      <p className="hint">
        To order, tell Genie "order it". You'll see a preview first.
      </p>
    </section>
  );
}
