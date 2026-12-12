"use strict";
for (const button of document.querySelectorAll(".triage-action")) {
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await action("/dashboard/alerts/" + button.dataset.id + "/status", { status: button.dataset.status });
      sessionStorage.setItem("cs-flash", "Alert moved to " + button.dataset.status + ".");
      location.reload();
    } catch (error) {
      notice(error.message);
      button.disabled = false;
    }
  });
}
const flash = sessionStorage.getItem("cs-flash");
if (flash) { notice(flash, true); sessionStorage.removeItem("cs-flash"); }
