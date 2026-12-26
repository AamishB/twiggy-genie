import { useState } from "react";
import { api } from "../api";
import { ALLERGENS, AREAS, CITIES, DIETS } from "../constants";

export default function Profile({ user, onSaved, onClose }) {
  const [form, setForm] = useState({
    name: user.name,
    diet: user.diet,
    allergens: user.allergens,
    city: user.city,
    area: user.area,
    address_line: user.address_line || "",
    default_budget: user.default_budget,
  });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [token, setToken] = useState(null);

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.value });
  const toggleAllergen = (a) =>
    setForm({
      ...form,
      allergens: form.allergens.includes(a)
        ? form.allergens.filter((x) => x !== a)
        : [...form.allergens, a],
    });

  async function save(event) {
    event.preventDefault();
    setError("");
    try {
      const updated = await api.updateMe({
        ...form,
        address_line: form.address_line || null,
        default_budget: Number(form.default_budget),
      });
      onSaved(updated);
      setMessage("Saved. Genie will use these from your next message.");
    } catch (err) {
      setError(err.message);
    }
  }

  async function createToken() {
    try {
      setToken(await api.createMcpToken("MCP client"));
    } catch (err) {
      setError(err.message);
    }
  }

  const mcpConfig =
    token &&
    JSON.stringify(
      {
        mcpServers: {
          twiggy: {
            url: `${window.location.origin}/mcp`,
            headers: { Authorization: `Bearer ${token.token}` },
          },
        },
      },
      null,
      2,
    );

  return (
    <div className="modal" onClick={onClose}>
      <form
        className="card"
        onSubmit={save}
        onClick={(e) => e.stopPropagation()}
      >
        <h2>Your profile</h2>
        <label className="field">
          Name
          <input
            value={form.name}
            onChange={set("name")}
            required
            maxLength={80}
          />
        </label>
        <div className="row">
          <label className="field">
            Diet
            <select value={form.diet} onChange={set("diet")}>
              {DIETS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Usual budget (₹)
            <input
              type="number"
              min="1"
              value={form.default_budget}
              onChange={set("default_budget")}
            />
          </label>
        </div>
        <div className="row">
          <label className="field">
            City
            <select value={form.city} onChange={set("city")}>
              {CITIES.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Area
            <select value={form.area} onChange={set("area")}>
              {AREAS.map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
          </label>
        </div>
        <label className="field">
          Address (shown on orders)
          <input
            value={form.address_line}
            onChange={set("address_line")}
            maxLength={200}
          />
        </label>
        <div className="field">
          Allergies
          <div className="checks">
            {ALLERGENS.map((a) => (
              <label key={a}>
                <input
                  type="checkbox"
                  checked={form.allergens.includes(a)}
                  onChange={() => toggleAllergen(a)}
                />{" "}
                {a.replace("_", " ")}
              </label>
            ))}
          </div>
        </div>

        {message && <p className="muted">{message}</p>}
        {error && <div className="error">{error}</div>}
        <div className="row">
          <button className="btn" type="submit">
            Save
          </button>
          <button className="btn-ghost" type="button" onClick={onClose}>
            Close
          </button>
        </div>

        <hr />
        <h3>Use Twiggy from Claude, Cursor or another MCP client</h3>
        <p className="muted">
          Create a token and add this to your client's MCP config. It's shown
          only once.
        </p>
        {token ? (
          <pre className="token">{mcpConfig}</pre>
        ) : (
          <button className="btn-ghost" type="button" onClick={createToken}>
            Create MCP token
          </button>
        )}
      </form>
    </div>
  );
}
