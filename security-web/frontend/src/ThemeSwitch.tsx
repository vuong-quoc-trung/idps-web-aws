import { useState } from "react";
import { Icon } from "./Icon";

export function ThemeSwitch() {
  const [dark, setDark] = useState(
    document.documentElement.dataset.theme === "dark",
  );

  return (
    <button
      type="button"
      className="theme-switch"
      aria-pressed={dark}
      aria-label="Chế độ tối"
      onClick={() => {
        const theme = dark ? "light" : "dark";
        document.documentElement.dataset.theme = theme;
        try {
          localStorage.setItem("websentinel-theme", theme);
        } catch {
          /* Theme still applies for the current session. */
        }
        setDark(!dark);
      }}
    >
      <Icon name={dark ? "moon" : "sun"} /> {dark ? "Tối" : "Sáng"}
    </button>
  );
}
