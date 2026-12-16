// Y-01-T12: expo-crypto's native module is an empty mock under jest-expo (randomUUID() returns
// undefined): use Node's crypto so idempotency keys and request ids are real UUIDs in tests.
jest.mock("expo-crypto", () => {
  const actual = jest.requireActual<Record<string, unknown>>("expo-crypto");
  const nodeCrypto = jest.requireActual<typeof import("node:crypto")>("node:crypto");
  return { ...actual, randomUUID: () => nodeCrypto.randomUUID() };
});
