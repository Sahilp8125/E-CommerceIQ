try { document.documentElement.dataset.theme = localStorage.getItem("commerceiq-theme") || "light"; } catch (_) {}
document.documentElement.classList.toggle("dark", document.documentElement.dataset.theme === "dark");
