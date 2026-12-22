var counter = 0;
function bad_name(value) {
  if (value == "1") {
    counter++;
  }
  try {
    JSON.parse(value);
  } catch (error) {}
  debugger;
}
bad_name("1");
