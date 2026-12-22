export function nextState(state, event) {
  switch (event.type) {
    case "a": return state.x && state.y ? 1 : 2;
    case "b": return state.x || state.y ? 3 : 4;
    case "c": return state.z ?? 5;
    case "d": return 6;
    case "e": return 7;
    case "f": return 8;
    default: return 0;
  }
}
