export const themes = ["auto", "light", "dark"] as const;
export type Theme = typeof themes[number];

/** Automatic is dark from 18:00 to 08:00, and all day if the device prefers dark. */
export function isDark(theme: Theme, hour: number, device: boolean) {
  return theme === "auto" ? device || hour >= 18 || hour < 8 : theme === "dark";
}

/** Switch between light and dark. If automatic looks the same as the new choice, it becomes automatic again. */
export function switchTheme(theme: Theme, hour: number, device: boolean): Theme {
  const dark = !isDark(theme, hour, device);
  return isDark("auto", hour, device) === dark ? "auto" : dark ? "dark" : "light";
}

export const themeKey = "mira.theme";
export const deviceDark = "(prefers-color-scheme: dark)";
/** Runs before the first paint, so the page never opens in the wrong theme. isDark is copied into it and has to work on its own. */
export const themeScript = `{let theme;try{theme=localStorage.getItem("${themeKey}")}catch{}
document.documentElement.dataset.theme=(${isDark})(theme??"auto",new Date().getHours(),matchMedia("${deviceDark}").matches)?"dark":"light"}`;
