import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./index.css";
import "./i18n";
import "./settings/preferences";
import App from "./App";
import { reactErrorHandlers } from "./monitoring";

createRoot(document.getElementById("root"), reactErrorHandlers).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>
);
