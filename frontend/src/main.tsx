import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "@/app/App";
import "@/index.css";

// Auto-seed default Lenskart session if no session exists and user hasn't explicitly signed out
if (
  typeof window !== "undefined" &&
  !window.sessionStorage.getItem("bwe.session.access_token") &&
  window.sessionStorage.getItem("bwe.session.explicit_signout") !== "true"
) {
  window.sessionStorage.setItem("bwe.session.access_token", "mock-lenskart-access-token");
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
