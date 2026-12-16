// The web page: the same console as gui.py, run in the browser by Pyodide (Python compiled to WebAssembly).
const FONTS = ["Arial 14px", "Arial 16px", "Arial 18px", "'Courier New' 14px", "'Times New Roman' 16px"];
let py, bridge, state, submenu = null, font = 0;
const $ = (id) => document.getElementById(id);

async function start() {
  py = await loadPyodide();
  const files = await (await fetch("web/files.json")).json();
  files.push("web/bridge.py");
  for (const f of files) {
    const text = await (await fetch(encodeURI(f))).text();
    const path = "/app/" + f.replace(/^web\//, "");
    py.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
    py.FS.writeFile(path, text);
  }
  py.runPython("import sys, os; sys.path.insert(0, '/app'); os.chdir('/app')");
  bridge = py.pyimport("bridge");
  refresh();
  $("output").textContent = "";
  show(JSON.parse(bridge.startup()));
  $("input").disabled = false;
  $("input").focus();
}

function show(lines) {
  const out = $("output");
  for (const line of lines) {
    const div = document.createElement("div");
    div.textContent = line;
    div.className = line[0] === "!" ? "problem" : line[0] === "*" ? "mine" : line[0] === "#" ? "comment" : "";
    out.appendChild(div);
  }
  out.scrollTop = out.scrollHeight;
}

function say(text) {
  if (!text.trim()) return;
  let lines = JSON.parse(bridge.enter(text));
  const restart = state.ui.commands.restart.toLowerCase();
  if (text.trim().toLowerCase().replace(/\.?$/, ".") === restart) {
    $("output").innerHTML = "";
    lines = lines.slice(1);
  }
  show(lines);
  refresh();
}

function button(row, label, action, enabled = true) {
  const b = document.createElement("button");
  b.textContent = label;
  b.disabled = !enabled;
  b.onclick = action;
  $(row).appendChild(b);
}

function open(menu) { submenu = menu; refresh(); }

function refresh() {
  state = JSON.parse(bridge.state());
  const ui = state.ui, c = ui.commands, b = ui.buttons;
  document.title = ui.title;
  $("title").textContent = ui.title;
  $("guide").textContent = b.guide;
  $("input").placeholder = ui.commands.help;
  for (const row of ["upper", "sub", "main"]) $(row).innerHTML = "";
  const typer = (s) => () => say(s);
  for (const key of ["clear", "restart", "undo", "redo"]) button("upper", c[key], typer(c[key]));
  const next = { guest: "expert", expert: "developer", developer: "guest" }[state.user];
  const login = c.login.replace("{0}", ui[next]);
  button("upper", login, typer(login));
  if (state.user === "developer") button("upper", c.test, typer(c.test));
  button("upper", b.more, () => open("more"), submenu !== "more");

  if (submenu === "reasoning") for (const f of state.files) { const s = c.read.replace("{0}", f); button("sub", s, typer(s)); }
  if (submenu === "more") for (const s of ui.more_examples) button("sub", s, typer(s));
  if (submenu === "language")
    for (const [code, name] of Object.entries(state.langs))
      button("sub", name, typer(c.language.replace("{0}", name)), code !== state.lang);
  if (submenu === "font")
    FONTS.forEach((f, i) => button("sub", f.replace(/'/g, ""), () => { font = i; $("output").style.font = f; refresh(); }, i !== font));

  if (submenu) button("main", b.back, () => open(null));
  else button("main", b.reasoning, () => open("reasoning"));
  button("main", b.language, () => open("language"), submenu !== "language");
  button("main", b.font, () => open("font"), submenu !== "font");
  button("main", c.help, typer(c.help));
}

$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { const t = e.target.value; e.target.value = ""; say(t); }
});
start().catch((e) => { $("output").textContent = "Could not start: " + e; });
