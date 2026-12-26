import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import Auth from "./components/Auth.jsx";
import CartPanel from "./components/CartPanel.jsx";
import Chat from "./components/Chat.jsx";
import Genie from "./components/Genie.jsx";
import Profile from "./components/Profile.jsx";
import Tracker from "./components/Tracker.jsx";

export default function App() {
  const [user, setUser] = useState(undefined); // undefined = still checking, null = logged out

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  if (user === undefined) return <div className="loading">Loading…</div>;
  if (!user) return <Auth onLoggedIn={setUser} />;
  return (
    <Main
      user={user}
      onUserChange={setUser}
      onLogout={async () => {
        await api.logout();
        setUser(null);
      }}
    />
  );
}

function Main({ user, onUserChange, onLogout }) {
  const [cart, setCart] = useState(null);
  const [orderId, setOrderId] = useState(null);
  const [pose, setPose] = useState("welcome");
  const [showProfile, setShowProfile] = useState(false);

  const refreshCart = useCallback(() => {
    api
      .cart()
      .then(setCart)
      .catch(() => {});
  }, []);

  const refreshOrder = useCallback(() => {
    api
      .orders()
      .then((list) => {
        const live = list.find(
          (o) => !["DELIVERED", "CANCELLED"].includes(o.status),
        );
        setOrderId(live ? live.id : (list[0]?.id ?? null));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    refreshCart();
    refreshOrder();
  }, [refreshCart, refreshOrder]);

  return (
    <div className="app">
      <header className="topbar">
        <div className="wordmark">
          Twiggy <span>Genie</span>
        </div>
        <div className="who">
          {user.name} · {user.city} · {user.diet}
          {user.allergens.length > 0 && ` · no ${user.allergens.join(", ")}`}
        </div>
        <button onClick={() => setShowProfile(true)}>Profile</button>
        <button onClick={onLogout}>Log out</button>
      </header>

      <main className="layout">
        <Chat
          onCartChanged={refreshCart}
          onOrderPlaced={refreshOrder}
          onPose={setPose}
        />
        <aside className="sidebar">
          <Genie pose={pose} />
          <CartPanel cart={cart} />
          {orderId && <Tracker key={orderId} orderId={orderId} />}
        </aside>
      </main>

      {showProfile && (
        <Profile
          user={user}
          onSaved={(updated) => {
            onUserChange(updated);
            refreshCart(); // the cart re-checks lines against the new profile
          }}
          onClose={() => setShowProfile(false)}
        />
      )}
    </div>
  );
}
