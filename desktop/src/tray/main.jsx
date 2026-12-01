import React from "react";
import ReactDOM from "react-dom/client";
import "../styles/fonts.css";
import "../styles/tokens.css";
import "../styles/reset.css";
import "../styles/design-system.css";
import { applyStored } from "../lib/theme.js";
import { installInputModality } from "../lib/inputModality.js";
import TrayApp from "./TrayApp.jsx";

applyStored();
installInputModality();
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <TrayApp />
  </React.StrictMode>,
);
