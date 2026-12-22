export function helper(...values: unknown[]) {
  return import("./index").then((module) => [module, values]);
}
