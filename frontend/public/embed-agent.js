(function () {
  var script = document.currentScript;
  if (!script) {
    return;
  }

  var agentId = script.getAttribute("data-agent-id");
  if (!agentId) {
    return;
  }

  var title = script.getAttribute("data-title") || "Chat";
  var position = script.getAttribute("data-position") || "right";
  var scriptUrl = new URL(script.src);
  var appOrigin = scriptUrl.origin;

  var root = document.createElement("div");
  root.style.position = "fixed";
  root.style.bottom = "20px";
  root.style.zIndex = "2147483000";
  root.style[position === "left" ? "left" : "right"] = "20px";
  document.body.appendChild(root);

  var button = document.createElement("button");
  button.type = "button";
  button.textContent = title;
  button.setAttribute("aria-label", title);
  button.style.border = "none";
  button.style.padding = "12px 16px";
  button.style.borderRadius = "999px";
  button.style.background = "#11b3a8";
  button.style.color = "#04131f";
  button.style.fontFamily = "system-ui, -apple-system, Segoe UI, sans-serif";
  button.style.fontSize = "14px";
  button.style.fontWeight = "700";
  button.style.cursor = "pointer";
  button.style.boxShadow = "0 10px 30px rgba(0,0,0,0.25)";

  var panel = document.createElement("div");
  panel.style.width = "360px";
  panel.style.maxWidth = "calc(100vw - 24px)";
  panel.style.height = "520px";
  panel.style.marginBottom = "10px";
  panel.style.borderRadius = "14px";
  panel.style.overflow = "hidden";
  panel.style.background = "#0b1220";
  panel.style.boxShadow = "0 20px 40px rgba(0,0,0,0.35)";
  panel.style.display = "none";

  var frame = document.createElement("iframe");
  frame.src = appOrigin + "/chat/" + encodeURIComponent(agentId);
  frame.style.width = "100%";
  frame.style.height = "100%";
  frame.style.border = "0";
  frame.setAttribute("title", "Embedded agent chat");

  panel.appendChild(frame);
  root.appendChild(panel);
  root.appendChild(button);

  button.addEventListener("click", function () {
    panel.style.display = panel.style.display === "none" ? "block" : "none";
  });
})();
