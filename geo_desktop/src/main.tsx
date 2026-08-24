import React from "react";
import ReactDOM from "react-dom/client";
import { MantineProvider } from "@mantine/core";
import "@mantine/core/styles.css";
import "./index.css";
import App from "./App";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <MantineProvider
      theme={{
        primaryColor: "geoBlue",
        defaultRadius: "sm",
        fontFamily: 'Inter, "Segoe UI", "Microsoft YaHei", sans-serif',
        headings: { fontFamily: 'Inter, "Segoe UI", "Microsoft YaHei", sans-serif' },
        colors: {
          geoBlue: ["#eaf2fc", "#d4e5f9", "#b4d0f2", "#8fb6e8", "#6397dc", "#3e7acb", "#1f67c1", "#174f98", "#123e78", "#0d2d59"],
        },
      }}
    >
      <App />
    </MantineProvider>
  </React.StrictMode>,
);
