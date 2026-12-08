import { Moon, Sun } from "lucide-react";
import { Button } from "./ui/button";
import { useEffect, useState } from "react";

export function ThemeToggle() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark" || (!localStorage.getItem("theme") && matchMedia("(prefers-color-scheme: dark)").matches));
  useEffect(() => { document.documentElement.classList.toggle("dark", dark); localStorage.setItem("theme", dark ? "dark" : "light"); }, [dark]);
  return <Button variant="ghost" size="icon" onClick={() => setDark((value) => !value)} aria-label={dark ? "Bật giao diện sáng" : "Bật giao diện tối"}>{dark ? <Sun className="size-5" /> : <Moon className="size-5" />}</Button>;
}
