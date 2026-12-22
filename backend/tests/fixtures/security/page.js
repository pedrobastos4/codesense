const { exec } = require("child_process");

export function show(element, value) {
  element.innerHTML = value;
  element.textContent = value;
}

export function run(name) {
  exec("convert " + name);
  exec("ls");
  return eval(name);
}
