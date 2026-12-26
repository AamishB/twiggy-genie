import { useState } from "react";
import { api } from "../api";
import { ALLERGENS, AREAS, CITIES, DIETS } from "../constants";

export default function Auth({ onLoggedIn }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({
    email: "",
    password: "",
    name: "",
    diet: "veg",
    allergens: [],
    city: "Bengaluru",
    area: "Central",
    default_budget: 500,
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key) => (event) =>
    setForm({ ...form, [key]: event.target.value });
  const toggleAllergen = (a) =>
    setForm({
      ...form,
      allergens: form.allergens.includes(a)
        ? form.allergens.filter((x) => x !== a)
        : [...form.allergens, a],
    });

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const user =
        mode === "login"
          ? await api.login(form.email, form.password)
          : await api.signup({
              ...form,
              default_budget: Number(form.default_budget),
            });
      onLoggedIn(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <form className="card" onSubmit={submit}>
        <img
          className="auth-hero"
          src="/art/genie/genie-welcome.webp"
          alt="Genie, Twiggy's food genie"
        />
        <h1 className="wordmark">
          Twiggy <span>Genie</span>
        </h1>
        <p className="muted">
          Tell Genie what you're craving. It knows your diet and allergies.
        </p>

        <div className="tabs">
          <button
            type="button"
            className={mode === "login" ? "active" : ""}
            onClick={() => setMode("login")}
          >
            Log in
          </button>
          <button
            type="button"
            className={mode === "signup" ? "active" : ""}
            onClick={() => setMode("signup")}
          >
            Sign up
          </button>
        </div>

        {mode === "signup" && (
          <label className="field">
            Name
            <input
              value={form.name}
              onChange={set("name")}
              required
              maxLength={80}
            />
          </label>
        )}
        <label className="field">
          Email
          <input
            type="email"
            value={form.email}
            onChange={set("email")}
            required
          />
        </label>
        <label className="field">
          Password
          <input
            type="password"
            value={form.password}
            onChange={set("password")}
            required
            minLength={8}
          />
        </label>

        {mode === "signup" && (
          <>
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
          </>
        )}

        {error && <div className="error">{error}</div>}
        <button className="btn wide" type="submit" disabled={busy}>
          {busy
            ? "Please wait…"
            : mode === "login"
              ? "Log in"
              : "Create account"}
        </button>
      </form>
    </div>
  );
}
