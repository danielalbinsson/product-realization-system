"use strict";
fetch("/health").then((response) => {
  if (!response.ok) throw new Error("Local server is unavailable.");
  return response.json();
}).then(() => { document.getElementById("status").textContent = "Local server ready. Your first feature is built through the factory's review flow."; })
  .catch(() => { document.getElementById("status").textContent = "The local server could not be reached. Refresh after restarting it."; });
